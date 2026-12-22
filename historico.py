"""Histórico das conferências. Só este arquivo conversa com o banco.

Sem configurar nada é um arquivo SQLite ao lado do programa. Com a variável DATABASE_URL
pode ser outro banco, como PostgreSQL. Não guarda imagem nem nome de pessoa.
"""

import os
from datetime import date, datetime, timedelta

from sqlalchemy import (Column, ForeignKey, Index, Integer, MetaData, Table, Text,
                        create_engine, func, insert, select)
from sqlalchemy.engine import make_url

ARQUIVO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "historico.db")
LIBERADO, BLOQUEADO = "liberado", "bloqueado"
PERIODOS = {"hoje": "Hoje", "7": "Últimos 7 dias", "30": "Últimos 30 dias", "tudo": "Tudo"}
POR_PAGINA = 100

_tabelas = MetaData()
CONFERENCIA = Table(
    "conferencia", _tabelas,
    Column("id", Integer, primary_key=True),
    Column("momento", Text, nullable=False),
    Column("cargo", Text, nullable=False),
    Column("situacao", Text, nullable=False),
    Index("conferencia_momento", "momento"),
)
# Uma linha por EPI que faltou, para o banco poder contar qual falta mais.
FALTA = Table(
    "falta", _tabelas,
    Column("conferencia_id", Integer, ForeignKey("conferencia.id", ondelete="CASCADE"), primary_key=True),
    Column("epi", Text, primary_key=True),
)


def _endereco(url):
    """Aceita o formato postgres:// que os provedores costumam dar."""
    url = make_url(url)
    if url.drivername in ("postgres", "postgresql"):
        url = url.set(drivername="postgresql+psycopg")
    return url


class Historico:
    def __init__(self, url=None):
        url = url or os.environ.get("DATABASE_URL") or f"sqlite:///{ARQUIVO}"
        self._motor = create_engine(_endereco(url), pool_pre_ping=True)
        _tabelas.create_all(self._motor)

    def fechar(self):
        self._motor.dispose()

    def registrar(self, cargo, faltando, momento=None):
        """`faltando` traz os nomes dos EPIs obrigatórios que não foram vistos."""
        momento = (momento or datetime.now()).isoformat(timespec="seconds")
        with self._motor.begin() as con:
            novo = con.execute(insert(CONFERENCIA).values(
                momento=momento, cargo=cargo, situacao=BLOQUEADO if faltando else LIBERADO,
            )).inserted_primary_key[0]
            if faltando:
                con.execute(insert(FALTA), [{"conferencia_id": novo, "epi": epi} for epi in faltando])
        return novo

    def consultar(self, periodo="7", cargo="", situacao="", pagina=1):
        """Totais, EPIs que mais faltam e uma página da lista, da mais nova para a mais antiga.

        Os totais seguem o período e o cargo; o filtro de situação só recorta a lista.
        """
        c = CONFERENCIA.c
        filtros = []
        if periodo != "tudo":
            inicio = date.today() - timedelta(days=0 if periodo == "hoje" else int(periodo) - 1)
            filtros.append(c.momento >= inicio.isoformat())  # a data é texto ISO, que ordena certo
        if cargo:
            filtros.append(c.cargo == cargo)

        with self._motor.connect() as con:
            contagem = dict(con.execute(
                select(c.situacao, func.count()).where(*filtros).group_by(c.situacao)).all())
            totais = {s: contagem.get(s, 0) for s in (LIBERADO, BLOQUEADO)}
            quantos = func.count().label("quantos")
            faltas = [tuple(linha) for linha in con.execute(
                select(FALTA.c.epi, quantos).join(CONFERENCIA).where(*filtros)
                .group_by(FALTA.c.epi).order_by(quantos.desc(), FALTA.c.epi))]

            na_lista = totais[situacao] if situacao else sum(totais.values())
            paginas = max(1, -(-na_lista // POR_PAGINA))
            pagina = min(max(1, pagina), paginas)
            if situacao:
                filtros.append(c.situacao == situacao)
            lista = [dict(linha, faltando=[]) for linha in con.execute(
                select(CONFERENCIA).where(*filtros).order_by(c.momento.desc(), c.id.desc())
                .limit(POR_PAGINA).offset((pagina - 1) * POR_PAGINA)).mappings()]
            por_id = {linha["id"]: linha for linha in lista}
            for conferencia_id, epi in con.execute(
                    select(FALTA).where(FALTA.c.conferencia_id.in_(por_id)).order_by(FALTA.c.epi)):
                por_id[conferencia_id]["faltando"].append(epi)
        return {"totais": {**totais, "total": sum(totais.values())}, "faltas": faltas,
                "lista": lista, "pagina": pagina, "paginas": paginas}
