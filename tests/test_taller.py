"""
Pruebas del taller: no necesitan internet ni llaves, y nunca mandan órdenes.

    python -m unittest -v

Revisan que cada estrategia devuelva señales válidas, que el backtest cobre
comisiones, que el tamaño de orden respete los mínimos de Bitget y que el bot
haga un ciclo completo en papel con un Bitget falso.
"""
import argparse
import math
import os
import sys
import unittest
from decimal import Decimal
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import backtest
import bot
import estrategias
from shared.orders import BitgetError, Spec, ok, qty_for

TODAS = [n for n in estrategias.disponibles() if n != "plantilla"]


def serie(n=900, base=100.0, paso_ms=60_000):
    """Velas sintéticas con subidas, bajadas y lateral, para ejercitar las reglas."""
    velas, c = [], base
    for i in range(n):
        c = c * (1 + 0.004 * math.sin(i / 25) + 0.002 * math.sin(i / 7))
        velas.append({"ts": 1_700_000_000_000 + i * paso_ms, "open": c * 0.999, "high": c * 1.003,
                      "low": c * 0.997, "close": c, "volumen": 10.0})
    return velas


class Estrategias(unittest.TestCase):
    def test_todas_cargan_y_tienen_lo_necesario(self):
        self.assertIn("tendencia", TODAS)
        for n in TODAS + ["plantilla"]:
            est = estrategias.cargar(n)
            self.assertIsInstance(est.PARAMS, dict, n)
            self.assertGreater(est.velas_necesarias(est.PARAMS), 0, n)

    def test_senal_siempre_es_1_menos1_o_0(self):
        velas = serie()
        for n in TODAS + ["plantilla"]:
            est = estrategias.cargar(n)
            m = est.velas_necesarias(est.PARAMS)
            vistas = set()
            for i in range(m, len(velas), 7):
                for pos in (1, -1, 0):
                    s = est.senal(velas[i - m + 1: i + 1], est.PARAMS, pos)
                    self.assertIn(s, (1, -1, 0), f"{n} devolvió {s}")
                    vistas.add(s)
            self.assertTrue(vistas - {0}, f"{n} nunca abrió posición en una serie con tendencias")

    def test_tendencia_sigue_la_direccion(self):
        est = estrategias.cargar("tendencia")
        sube = [{"close": 100 + i} for i in range(400)]
        baja = [{"close": 500 - i} for i in range(400)]
        self.assertEqual(est.senal(sube, est.PARAMS, 0), 1)
        self.assertEqual(est.senal(baja, est.PARAMS, 0), -1)

    def test_info_no_falla(self):
        velas = serie()
        for n in TODAS:
            est = estrategias.cargar(n)
            if hasattr(est, "info"):
                self.assertIsInstance(est.info(velas, est.PARAMS), str)

    def test_estrategia_inexistente_da_mensaje_claro(self):
        with self.assertRaises(SystemExit) as e:
            estrategias.cargar("no_existe")
        self.assertIn("Disponibles", str(e.exception))

    def test_velas_de_bitget_ordena_y_convierte(self):
        rows = [["2000", "2", "3", "1", "2.5", "9"], ["1000", "1", "2", "0.5", "1.5", "8"]]
        v = estrategias.velas_de_bitget(rows)
        self.assertEqual([x["ts"] for x in v], [1000, 2000])
        self.assertEqual(v[0]["close"], 1.5)


class Backtest(unittest.TestCase):
    def test_comision_en_cada_cambio(self):
        class Siempre:      # estrategia que alterna largo/corto en cada vela
            PARAMS = {}
            velas_necesarias = staticmethod(lambda p: 1)
            senal = staticmethod(lambda v, p, pos: -1 if pos == 1 else 1)
        plano = [{"ts": i, "open": 100, "high": 100, "low": 100, "close": 100, "volumen": 0} for i in range(11)]
        rets, ops = backtest.simular(Siempre, {}, plano)
        # precio plano: todo lo que se pierde son comisiones
        self.assertLess(sum(rets), 0)
        self.assertTrue(all(o < 0 for o in ops))

    def test_resumen(self):
        r = backtest.resumen([0.1, -0.5, 0.2], [0.1, -0.2])
        self.assertAlmostEqual(r["total"], 1.1 * 0.5 * 1.2 - 1)
        self.assertAlmostEqual(r["dd"], -0.5)
        self.assertEqual(r["ops"], 2)
        self.assertEqual(r["acierto"], 0.5)

    def test_barajar_conserva_largo_e_inicio(self):
        v = serie(200)
        b = backtest.barajar(v, 1)
        self.assertEqual(len(b), len(v))
        self.assertEqual(b[0]["close"], v[0]["close"])

    def test_parametros_desde_terminal(self):
        est = estrategias.cargar("tendencia")
        ap = argparse.ArgumentParser()
        p = backtest.parametros(est, ["--rapida", "20", "--lenta", "200"], ap)
        self.assertEqual(p, {"rapida": 20, "lenta": 200})
        with self.assertRaises(SystemExit):
            with mock.patch("sys.stderr"):
                backtest.parametros(est, ["--no-existe", "3"], ap)


class Ordenes(unittest.TestCase):
    BTC = Spec("BTCUSDT", Decimal("0.0001"), Decimal("0.0001"), Decimal("5"))

    def test_qty_redondea_al_paso(self):
        q = qty_for(10, 47_500, self.BTC)
        self.assertEqual(q, "0.0002")
        self.assertGreaterEqual(Decimal(q) * 47_500, 5)

    def test_debajo_del_minimo(self):
        self.assertIsNone(qty_for(3, 47_500, self.BTC))
        q = Decimal(qty_for(3, 47_500, self.BTC, at_least_min=True))
        self.assertGreaterEqual(q * 47_500, Decimal("5"))
        self.assertEqual(q % self.BTC.qty_step, 0)

    def test_ok_levanta_error_de_bitget(self):
        self.assertEqual(ok({"code": "00000"})["code"], "00000")
        with self.assertRaises(BitgetError) as e:
            ok({"code": "40009", "msg": "sign error"})
        self.assertEqual(e.exception.code, "40009")


class BitgetFalso:
    """Responde como Bitget con velas que primero suben y luego caen."""

    def __init__(self, velas):
        self.velas, self.i, self.ordenes = velas, 300, []

    def get_kline(self, symbol, tf, limit=100):
        v = self.velas[max(0, self.i - limit): self.i]
        return {"code": "00000", "data": [[str(x["ts"]), x["open"], x["high"], x["low"], x["close"], 1] for x in v]}

    def get_tickers(self, symbol=None):
        return {"code": "00000", "data": [{"lastPrice": str(self.velas[self.i - 1]["close"])}]}

    def get_instruments(self, symbol=None):
        return {"code": "00000", "data": [{"symbol": "BTCUSDT", "quantityMultiplier": "0.0001",
                                           "minOrderQty": "0.0001", "minOrderAmount": "5"}]}

    def place_order(self, *a, **k):          # no debe llamarse en papel
        self.ordenes.append((a, k))
        return {"code": "00000", "data": {"orderId": "1"}}


def args(**kw):
    base = dict(estrategia="tendencia", live=False, symbol="BTCUSDT", tf="1m", usdt=10, apalancamiento=2,
                stop=0.02, perdida_max=0.10, cada=0, once=True, cerrar_al_salir=False, real=False,
                nombre="", horario=None, dias="todos", zona="America/Mexico_City")
    base.update(kw)
    return argparse.Namespace(**base)


class BotEnPapel(unittest.TestCase):
    def armar(self, velas, **kw):
        falso = BitgetFalso(velas)
        with mock.patch.object(bot, "client_from_env", return_value=falso):
            est = estrategias.cargar("tendencia")
            b = bot.Bot(args(**kw), est, dict(est.PARAMS))
        return b, falso

    def test_ciclo_abre_y_nunca_manda_ordenes(self):
        velas = [{"ts": 1_700_000_000_000 + i * 60_000, "open": 100 + i, "high": 101 + i, "low": 99 + i,
                  "close": 100 + i, "volumen": 1} for i in range(320)]
        b, falso = self.armar(velas)
        with self.assertLogs("bot", "INFO"):
            b.ciclo()
        self.assertEqual(b.pos, 1)
        self.assertEqual(falso.ordenes, [])

    def test_cambio_de_senal_cierra_y_abre_al_reves(self):
        sube = [100 + i for i in range(300)]
        baja = [sube[-1] * 0.995 ** i for i in range(1, 200)]
        velas = [{"ts": 1_700_000_000_000 + i * 60_000, "open": c, "high": c, "low": c, "close": c, "volumen": 1}
                 for i, c in enumerate(sube + baja)]
        b, falso = self.armar(velas, stop=1.0)
        with self.assertLogs("bot", "INFO"):
            b.ciclo()
            self.assertEqual(b.pos, 1)
            falso.i = len(velas)
            b.ciclo()
        self.assertEqual(b.pos, -1)
        self.assertNotEqual(b.pnl, 0)
        self.assertEqual(falso.ordenes, [])

    def test_stop_cierra_la_posicion(self):
        velas = [{"ts": 1_700_000_000_000 + i * 60_000, "open": 100 + i, "high": 100 + i, "low": 100 + i,
                  "close": 100 + i, "volumen": 1} for i in range(400)]
        b, falso = self.armar(velas, stop=0.02)
        with self.assertLogs("bot", "INFO"):
            b.ciclo()
            b.entrada = b.entrada * 1.10      # simula una caída de ~9 % contra el largo
            b.ciclo()
        self.assertEqual(b.pos, 0)
        self.assertLess(b.pnl, 0)


class HorarioDeOperacion(unittest.TestCase):
    def en(self, h, dia=15):          # 15 dic 2026 es martes
        from datetime import datetime
        from zoneinfo import ZoneInfo
        return datetime(2026, 12, dia, h, 30, tzinfo=ZoneInfo("America/Mexico_City"))

    def test_horario_de_oficina(self):
        from shared.horario import Horario
        h = Horario("09:00-16:00", "lun-vie")
        self.assertTrue(h.abierto(self.en(10)))
        self.assertFalse(h.abierto(self.en(17)))
        self.assertFalse(h.abierto(self.en(10, dia=19)))     # sábado

    def test_cruza_medianoche(self):
        from shared.horario import Horario
        h = Horario("22:00-02:00", "lun-vie")
        self.assertTrue(h.abierto(self.en(23)))
        self.assertTrue(h.abierto(self.en(1)))                # madrugada del martes cuenta como lunes
        self.assertFalse(h.abierto(self.en(1, dia=14)))       # madrugada del lunes = domingo
        self.assertFalse(h.abierto(self.en(12)))

    def test_fuera_de_horario_cierra_y_no_abre(self):
        velas = [{"ts": 1_700_000_000_000 + i * 60_000, "open": 100 + i, "high": 100 + i, "low": 100 + i,
                  "close": 100 + i, "volumen": 1} for i in range(400)]
        b, falso = BotEnPapel.armar(None, velas)
        with self.assertLogs("bot", "INFO"):
            b.ciclo()
            self.assertEqual(b.pos, 1)
            with mock.patch.object(b.horario, "abierto", return_value=False):
                b.ciclo()
                self.assertEqual(b.pos, 0)
                b.ciclo()
                self.assertEqual(b.pos, 0)
        self.assertEqual(falso.ordenes, [])


class SinMargen(unittest.TestCase):
    def test_reconoce_falta_de_margen(self):
        from shared.orders import BitgetError
        self.assertTrue(bot.sin_margen(BitgetError("40762", "The order amount exceeds the balance")))
        self.assertTrue(bot.sin_margen(BitgetError("99999", "Insufficient balance")))
        self.assertFalse(bot.sin_margen(BitgetError("40774", "unilateral position type")))


class Seguridad(unittest.TestCase):
    def correr_main(self, argv, env):
        with mock.patch.object(sys, "argv", ["bot.py"] + argv), mock.patch.dict(os.environ, env, clear=False), \
             mock.patch.object(bot, "load_dotenv"), mock.patch("sys.stderr"):
            with self.assertRaises(SystemExit) as e:
                bot.main()
        return e.exception.code

    def test_live_sin_llaves_no_arranca(self):
        env = {"BITGET_API_KEY": "", "BITGET_PASSPHRASE": "", "BITGET_SECRET_KEY": "", "BITGET_DEMO": "0"}
        self.assertEqual(self.correr_main(["--live", "--real"], env), 2)

    def test_real_sin_confirmar_no_arranca(self):
        env = {"BITGET_API_KEY": "x", "BITGET_PASSPHRASE": "x", "BITGET_SECRET_KEY": "x", "BITGET_DEMO": "0"}
        with mock.patch.object(bot, "Bot") as B:
            self.assertEqual(self.correr_main(["--live"], env), 2)
            B.assert_not_called()

    def test_lenta_menor_que_rapida_no_arranca(self):
        self.assertEqual(self.correr_main(["--rapida", "50", "--lenta", "10"], {}), 2)


if __name__ == "__main__":
    unittest.main()
