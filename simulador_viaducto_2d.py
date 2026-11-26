"""
Simulador de Tráfico Vehicular con Animación 2D (con botón Pausar / Reanudar)
Corredor: Dosquebradas -> Viaducto César Gaviria Trujillo -> Pereira
Enfoque: Teoría General de Sistemas (TGS)
Franja: 6:00 a. m. a 8:00 a. m. (7.200 segundos)
"""

from __future__ import annotations
import csv
import json
import math
import random
import statistics
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation
from matplotlib.collections import PatchCollection
from matplotlib.patches import Rectangle, Polygon
from matplotlib.widgets import Button


# =============================================================================
# 1. ELEMENTOS DEL SISTEMA (VEHÍCULOS, VÍAS, SEÑALIZACIÓN, PERSONAS)
# =============================================================================

@dataclass
class PerfilVehiculo:
    tipo: str
    longitud_m: float
    vel_max_ms: float
    acel_ms2: float
    decel_ms2: float
    brecha_min_m: float
    agilidad_cambio: float
    color: str
    ancho_visual: float


PERFILES_VEHICULOS: Dict[str, PerfilVehiculo] = {
    "carro": PerfilVehiculo(
        tipo="carro", longitud_m=4.5, vel_max_ms=13.9,
        acel_ms2=2.0, decel_ms2=4.0, brecha_min_m=2.5, agilidad_cambio=0.55,
        color="#2563eb", ancho_visual=1.5
    ),
    "moto": PerfilVehiculo(
        tipo="moto", longitud_m=2.2, vel_max_ms=15.3,
        acel_ms2=3.0, decel_ms2=4.5, brecha_min_m=1.4, agilidad_cambio=0.85,
        color="#f59e0b", ancho_visual=0.9
    ),
    "transporte_publico": PerfilVehiculo(
        tipo="transporte_publico", longitud_m=11.0, vel_max_ms=11.1,
        acel_ms2=1.2, decel_ms2=3.0, brecha_min_m=3.5, agilidad_cambio=0.20,
        color="#10b981", ancho_visual=1.8
    ),
}


@dataclass
class Semaforo:
    nombre: str
    posicion_m: float
    verde_s: int
    amarillo_s: int
    rojo_s: int
    desfase_s: int = 0

    def estado(self, t: int) -> str:
        ciclo = self.verde_s + self.amarillo_s + self.rojo_s
        fase = (t + self.desfase_s) % ciclo
        if fase < self.verde_s:
            return "VERDE"
        if fase < self.verde_s + self.amarillo_s:
            return "AMARILLO"
        return "ROJO"


@dataclass
class PasoPeatonal:
    nombre: str
    posicion_m: float
    prob_cruce_por_seg: float = 0.007
    duracion_cruce_s: int = 9
    tiempo_restante_s: int = 0

    def actualizar(self, rng: random.Random) -> bool:
        if self.tiempo_restante_s > 0:
            self.tiempo_restante_s -= 1
            return True
        if rng.random() < self.prob_cruce_por_seg:
            self.tiempo_restante_s = self.duracion_cruce_s
            return True
        return False


@dataclass
class ConfigViaducto:
    """Configuración del corredor Dosquebradas - Viaducto - Pereira (1.800 m)."""
    nombre: str
    descripcion: str
    semilla: int = 42

    hora_inicio_h: int = 6
    duracion_s: int = 7200          # 6:00 a. m. a 8:00 a. m.
    intervalo_reporte_s: int = 300  # Registro cada 5 min

    # Geometría del corredor (Dosquebradas -> Viaducto -> Pereira)
    longitud_corredor_m: float = 1800.0
    viaducto_inicio_m: float = 550.0
    viaducto_fin_m: float = 1250.0  # ~700 m de puente atirantado
    num_carriles: int = 2
    vel_limite_via_ms: float = 13.9  # 50 km/h
    estado_via: float = 1.0
    cierre_carril: Optional[Tuple[int, float, float]] = None

    # Paraderos antes y después del Viaducto
    paraderos_m: List[float] = field(default_factory=lambda: [260.0, 1460.0])

    # Demanda vehicular (sentido Dosquebradas -> Pereira en hora pico)
    demanda_base_vh: float = 950.0
    demanda_pico_vh: float = 1750.0
    proporcion_vehiculos: Dict[str, float] = field(
        default_factory=lambda: {"carro": 0.44, "moto": 0.44, "transporte_publico": 0.12}
    )

    # Semáforos en accesos y salidas del Viaducto
    semaforos: List[Semaforo] = field(default_factory=lambda: [
        Semaforo("La Popa (Dosq.)", 420.0, verde_s=48, amarillo_s=4, rojo_s=28, desfase_s=0),
        Semaforo("Salida Viaducto", 1340.0, verde_s=45, amarillo_s=4, rojo_s=31, desfase_s=18),
        Semaforo("Ingreso Pereira", 1680.0, verde_s=42, amarillo_s=4, rojo_s=34, desfase_s=32),
    ])

    # Personas (conductores, pasajeros y peatones)
    imprudencia_conductores: float = 0.12
    tiempo_parada_bus_s: Tuple[int, int] = (10, 16)
    pasos_peatonales: List[PasoPeatonal] = field(default_factory=lambda: [
        PasoPeatonal("Cebra La Popa", 340.0, prob_cruce_por_seg=0.006, duracion_cruce_s=8),
        PasoPeatonal("Cebra Pereira", 1560.0, prob_cruce_por_seg=0.008, duracion_cruce_s=9),
    ])


@dataclass
class Vehiculo:
    id_veh: int
    perfil: PerfilVehiculo
    carril: int
    posicion_m: float
    velocidad_ms: float
    t_entrada_s: int
    tiempo_espera_s: int = 0
    cruzo_sensor: bool = False
    paradas_realizadas: set = field(default_factory=set)
    tiempo_parada_restante_s: int = 0


# =============================================================================
# 2. MOTOR DE SIMULACIÓN PASO A PASO
# =============================================================================

class SimuladorViaducto:
    def __init__(self, config: ConfigViaducto):
        self.cfg = config
        self.rng = random.Random(config.semilla)
        self.t_actual = 0
        self.vehiculos: List[Vehiculo] = []
        self.cola_entrada: List[str] = []
        self.siguiente_id = 1

        # Sensor de aforo ubicado en el centro del Viaducto
        self.pos_sensor_m = (config.viaducto_inicio_m + config.viaducto_fin_m) * 0.5
        self.volumen_acumulado = 0

        self.pasos_peatonales = [
            PasoPeatonal(p.nombre, p.posicion_m, p.prob_cruce_por_seg, p.duracion_cruce_s)
            for p in config.pasos_peatonales
        ]
        self.pasos_activos_pos: List[float] = []

        # Datos para gráficas en vivo y exportación
        self.conteo_intervalo = {"carro": 0, "moto": 0, "transporte_publico": 0}
        self.velocidades_intervalo: List[float] = []
        self.hist_minutos: List[float] = []
        self.hist_velocidad_kmh: List[float] = []
        self.hist_vehiculos_via: List[int] = []

        self.series_tiempo: List[dict] = []
        self.viajes_completados: List[dict] = []

    def formato_hora(self, t_seg: int) -> str:
        total_min = self.cfg.hora_inicio_h * 60 + (t_seg // 60)
        h = (total_min // 60) % 24
        m = total_min % 60
        s = t_seg % 60
        return f"{h:02d}:{m:02d}:{s:02d}"

    def _demanda_en_t(self, t: int) -> float:
        frac = t / self.cfg.duracion_s
        factor_pico = math.exp(-((frac - 0.52) ** 2) / (2 * 0.22 ** 2))
        return self.cfg.demanda_base_vh + (self.cfg.demanda_pico_vh - self.cfg.demanda_base_vh) * factor_pico

    def _elegir_tipo_vehiculo(self) -> str:
        r = self.rng.random()
        acum = 0.0
        for tipo, prob in self.cfg.proporcion_vehiculos.items():
            acum += prob
            if r <= acum:
                return tipo
        return "carro"

    def _generar_llegadas(self, t: int) -> None:
        tasa_seg = self._demanda_en_t(t) / 3600.0
        llegadas = int(tasa_seg)
        if self.rng.random() < (tasa_seg - llegadas):
            llegadas += 1

        for _ in range(llegadas):
            self.cola_entrada.append(self._elegir_tipo_vehiculo())

        while self.cola_entrada:
            tipo = self.cola_entrada[0]
            perfil = PERFILES_VEHICULOS[tipo]
            carriles = [0, 1] if tipo == "transporte_publico" else self.rng.sample(
                range(self.cfg.num_carriles), self.cfg.num_carriles
            )
            insertado = False
            for c in carriles:
                en_carril = [v for v in self.vehiculos if v.carril == c]
                mas_cercano = min((v.posicion_m - v.perfil.longitud_m for v in en_carril), default=9999.0)
                if mas_cercano > perfil.longitud_m + perfil.brecha_min_m + 3.0:
                    self.vehiculos.append(Vehiculo(
                        id_veh=self.siguiente_id,
                        perfil=perfil,
                        carril=c,
                        posicion_m=0.0,
                        velocidad_ms=min(perfil.vel_max_ms, self.cfg.vel_limite_via_ms) * 0.6,
                        t_entrada_s=t,
                    ))
                    self.siguiente_id += 1
                    self.cola_entrada.pop(0)
                    insertado = True
                    break
            if not insertado:
                break

    def _espacio_seguro_en_carril(self, veh: Vehiculo, carril_dest: int) -> bool:
        if not (0 <= carril_dest < self.cfg.num_carriles):
            return False
        if self.cfg.cierre_carril:
            c_cerr, x_ini, x_fin = self.cfg.cierre_carril
            if carril_dest == c_cerr and (x_ini - 35.0) <= veh.posicion_m <= x_fin:
                return False

        margen_adel = veh.perfil.brecha_min_m + veh.velocidad_ms * 0.8
        margen_atras = 4.0 if veh.perfil.tipo == "moto" else 7.0
        for otro in self.vehiculos:
            if otro.carril != carril_dest or otro.id_veh == veh.id_veh:
                continue
            diff = otro.posicion_m - veh.posicion_m
            if diff >= 0 and (diff - otro.perfil.longitud_m) < margen_adel:
                return False
            if diff < 0 and (-diff - veh.perfil.longitud_m) < margen_atras:
                return False
        return True

    def _obstaculo_mas_cercano(self, veh: Vehiculo, lider: Optional[Vehiculo], t: int) -> Tuple[float, float]:
        dist_min, vel_obs = 9999.0, 9999.0

        if lider is not None:
            gap = (lider.posicion_m - lider.perfil.longitud_m) - veh.posicion_m
            if gap < dist_min:
                dist_min, vel_obs = gap, lider.velocidad_ms

        for sem in self.cfg.semaforos:
            if sem.posicion_m > veh.posicion_m:
                est = sem.estado(t)
                if est == "ROJO" or (est == "AMARILLO" and (sem.posicion_m - veh.posicion_m) > 12.0):
                    gap = sem.posicion_m - veh.posicion_m
                    if gap < dist_min:
                        dist_min, vel_obs = gap, 0.0

        for pos_p in self.pasos_activos_pos:
            if pos_p > veh.posicion_m:
                gap = pos_p - veh.posicion_m
                if gap < dist_min:
                    dist_min, vel_obs = gap, 0.0

        if self.cfg.cierre_carril:
            c_cerr, x_ini, _ = self.cfg.cierre_carril
            if veh.carril == c_cerr and x_ini > veh.posicion_m:
                gap = x_ini - veh.posicion_m
                if gap < dist_min:
                    dist_min, vel_obs = gap, 0.0

        if veh.perfil.tipo == "transporte_publico":
            for idx, pos_par in enumerate(self.cfg.paraderos_m):
                if idx not in veh.paradas_realizadas and pos_par > veh.posicion_m:
                    gap = pos_par - veh.posicion_m
                    if gap < dist_min:
                        dist_min, vel_obs = gap, 0.0

        return dist_min, vel_obs

    def paso(self) -> bool:
        """Avanza 1 segundo de simulación. Devuelve False si ya terminó."""
        if self.t_actual >= self.cfg.duracion_s:
            return False

        t = self.t_actual
        self._generar_llegadas(t)
        self.pasos_activos_pos = [p.posicion_m for p in self.pasos_peatonales if p.actualizar(self.rng)]

        # Cambios de carril
        por_carril: Dict[int, List[Vehiculo]] = {c: [] for c in range(self.cfg.num_carriles)}
        for v in self.vehiculos:
            por_carril[v.carril].append(v)
        for c in por_carril:
            por_carril[c].sort(key=lambda x: x.posicion_m, reverse=True)

        for c in range(self.cfg.num_carriles):
            lista = por_carril[c]
            for i, v in enumerate(lista):
                if v.tiempo_parada_restante_s > 0:
                    continue
                lider = lista[i - 1] if i > 0 else None
                necesita = False
                if self.cfg.cierre_carril:
                    c_cerr, x_ini, x_fin = self.cfg.cierre_carril
                    if v.carril == c_cerr and (x_ini - 80.0) <= v.posicion_m <= x_fin:
                        necesita = True
                if lider is not None:
                    gap = (lider.posicion_m - lider.perfil.longitud_m) - v.posicion_m
                    if gap < 22.0 and lider.velocidad_ms < v.perfil.vel_max_ms * 0.65:
                        necesita = True
                if necesita and self.rng.random() < v.perfil.agilidad_cambio:
                    for c_dest in (c - 1, c + 1):
                        if self._espacio_seguro_en_carril(v, c_dest):
                            v.carril = c_dest
                            break

        # Reordenar tras cambios de carril
        por_carril = {c: [] for c in range(self.cfg.num_carriles)}
        for v in self.vehiculos:
            por_carril[v.carril].append(v)
        for c in por_carril:
            por_carril[c].sort(key=lambda x: x.posicion_m, reverse=True)

        # Movimiento longitudinal
        activos: List[Vehiculo] = []
        for c in range(self.cfg.num_carriles):
            lista = por_carril[c]
            for i, v in enumerate(lista):
                if v.tiempo_parada_restante_s > 0:
                    v.tiempo_parada_restante_s -= 1
                    v.velocidad_ms = 0.0
                    v.tiempo_espera_s += 1
                    activos.append(v)
                    continue

                if v.perfil.tipo == "transporte_publico":
                    for idx, pos_par in enumerate(self.cfg.paraderos_m):
                        if idx not in v.paradas_realizadas and abs(v.posicion_m - pos_par) <= 4.0:
                            v.paradas_realizadas.add(idx)
                            v.tiempo_parada_restante_s = self.rng.randint(*self.cfg.tiempo_parada_bus_s)
                            v.velocidad_ms = 0.0
                            break
                    if v.tiempo_parada_restante_s > 0:
                        v.tiempo_espera_s += 1
                        activos.append(v)
                        continue

                lider = lista[i - 1] if i > 0 else None
                dist_obs, vel_obs = self._obstaculo_mas_cercano(v, lider, t)
                v_libre = min(v.perfil.vel_max_ms, self.cfg.vel_limite_via_ms) * self.cfg.estado_via
                gap_eff = max(0.0, dist_obs - v.perfil.brecha_min_m)

                if vel_obs >= 900:
                    v_segura = v_libre
                else:
                    v_segura = math.sqrt(max(0.0, (vel_obs ** 2) + 2.0 * v.perfil.decel_ms2 * gap_eff))

                v_obj = min(v_libre, v_segura)
                if v_obj > v.velocidad_ms:
                    nueva_v = min(v_obj, v.velocidad_ms + v.perfil.acel_ms2)
                    if self.rng.random() < self.cfg.imprudencia_conductores:
                        nueva_v = max(0.0, nueva_v - 0.8)
                else:
                    nueva_v = max(v_obj, v.velocidad_ms - v.perfil.decel_ms2 * 1.3)

                v.velocidad_ms = max(0.0, nueva_v)
                pos_ant = v.posicion_m
                v.posicion_m += v.velocidad_ms

                if v.velocidad_ms < 0.8:
                    v.tiempo_espera_s += 1

                if not v.cruzo_sensor and pos_ant < self.pos_sensor_m <= v.posicion_m:
                    v.cruzo_sensor = True
                    self.volumen_acumulado += 1
                    self.conteo_intervalo[v.perfil.tipo] += 1

                if v.posicion_m >= self.cfg.longitud_corredor_m:
                    t_rec = t - v.t_entrada_s + 1
                    self.viajes_completados.append({
                        "id_vehiculo": v.id_veh,
                        "tipo": v.perfil.tipo,
                        "hora_entrada": self.formato_hora(v.t_entrada_s),
                        "hora_salida": self.formato_hora(t),
                        "tiempo_recorrido_min": round(t_rec / 60.0, 2),
                        "tiempo_espera_min": round(v.tiempo_espera_s / 60.0, 2),
                        "velocidad_promedio_kmh": round((self.cfg.longitud_corredor_m / t_rec) * 3.6, 2),
                    })
                else:
                    activos.append(v)

        self.vehiculos = activos

        vel_actual_kmh = (
            statistics.mean(v.velocidad_ms for v in self.vehiculos) * 3.6
            if self.vehiculos else 0.0
        )
        self.velocidades_intervalo.append(vel_actual_kmh)

        if t % 30 == 0:
            self.hist_minutos.append(t / 60.0)
            self.hist_velocidad_kmh.append(vel_actual_kmh)
            self.hist_vehiculos_via.append(len(self.vehiculos))

        if (t + 1) % self.cfg.intervalo_reporte_s == 0:
            self.series_tiempo.append({
                "hora": self.formato_hora(t + 1)[:5],
                "minuto_sim": (t + 1) // 60,
                "volumen_total": sum(self.conteo_intervalo.values()),
                "volumen_carros": self.conteo_intervalo["carro"],
                "volumen_motos": self.conteo_intervalo["moto"],
                "volumen_transporte_publico": self.conteo_intervalo["transporte_publico"],
                "velocidad_promedio_kmh": round(statistics.mean(self.velocidades_intervalo), 2),
                "vehiculos_en_corredor": len(self.vehiculos),
                "cola_entrada": len(self.cola_entrada),
            })
            self.conteo_intervalo = {"carro": 0, "moto": 0, "transporte_publico": 0}
            self.velocidades_intervalo = []

        self.t_actual += 1
        return True

    def exportar_documentacion(self, carpeta_base: Path) -> None:
        carpeta = carpeta_base / self.cfg.nombre
        carpeta.mkdir(parents=True, exist_ok=True)

        tiempos = [v["tiempo_recorrido_min"] for v in self.viajes_completados]
        vels = [v["velocidad_promedio_kmh"] for v in self.viajes_completados]

        meta = asdict(self.cfg)
        meta["resumen"] = {
            "segundos_simulados": self.t_actual,
            "volumen_sensor_viaducto": self.volumen_acumulado,
            "viajes_completados": len(self.viajes_completados),
            "velocidad_promedio_kmh": round(statistics.mean(vels), 2) if vels else 0.0,
            "tiempo_recorrido_prom_min": round(statistics.mean(tiempos), 2) if tiempos else 0.0,
        }
        with open(carpeta / "metadata.json", "w", encoding="utf-8") as f:
            json.dump(meta, f, indent=2, ensure_ascii=False)

        if self.series_tiempo:
            with open(carpeta / "series_tiempo_5min.csv", "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=self.series_tiempo[0].keys())
                w.writeheader()
                w.writerows(self.series_tiempo)

        if self.viajes_completados:
            with open(carpeta / "viajes_completados.csv", "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=self.viajes_completados[0].keys())
                w.writeheader()
                w.writerows(self.viajes_completados)
        print(f"Documentación guardada en: {carpeta}")


# =============================================================================
# 3. VISUALIZACIÓN Y ANIMACIÓN 2D CON BOTÓN PAUSAR / REANUDAR
# =============================================================================

class AnimadorViaducto2D:
    def __init__(self, sim: SimuladorViaducto, pasos_por_frame: int = 4):
        self.sim = sim
        self.cfg = sim.cfg
        self.pasos_por_frame = pasos_por_frame
        self.pausado = False

        self.fig = plt.figure(figsize=(14, 7.8), facecolor="#0f172a")
        self.fig.canvas.manager.set_window_title(f"Simulación 2D - {self.cfg.nombre}")

        # Cuadrícula dejando margen superior para el botón Pausar/Reanudar
        gs = self.fig.add_gridspec(2, 1, height_ratios=[2.2, 1.0], hspace=0.32, top=0.90)
        self.ax_via = self.fig.add_subplot(gs[0])
        self.ax_tel = self.fig.add_subplot(gs[1])
        self.ax_tel2 = self.ax_tel.twinx()

        # Botón Pausar / Reanudar
        ax_btn = self.fig.add_axes([0.78, 0.925, 0.12, 0.05])
        self.btn_pausa = Button(ax_btn, "Pausar", color="#1e293b", hovercolor="#334155")
        self.btn_pausa.label.set_color("#f8fafc")
        self.btn_pausa.label.set_fontweight("bold")
        for spine in ax_btn.spines.values():
            spine.set_edgecolor("#38bdf8")
        self.btn_pausa.on_clicked(self._alternar_pausa)

        self._dibujar_escenario_estatico()
        self._inicializar_elementos_dinamicos()

    def _alternar_pausa(self, _event) -> None:
        self.pausado = not self.pausado
        if self.pausado:
            self.anim.event_source.stop()
            self.btn_pausa.label.set_text("Reanudar")
        else:
            self.anim.event_source.start()
            self.btn_pausa.label.set_text("Pausar")
        self.fig.canvas.draw_idle()

    def _dibujar_escenario_estatico(self) -> None:
        ax = self.ax_via
        ax.set_facecolor("#1e293b")
        ax.set_xlim(-30, self.cfg.longitud_corredor_m + 30)
        ax.set_ylim(-14, 19)
        ax.set_yticks([])
        ax.set_xlabel("Distancia a lo largo del corredor (metros) — Sentido: Dosquebradas → Pereira", color="#cbd5e1")
        ax.tick_params(axis="x", colors="#cbd5e1")

        v_ini = self.cfg.viaducto_inicio_m
        v_fin = self.cfg.viaducto_fin_m

        # Zonas urbanas y Cañón del Río Otún
        ax.add_patch(Rectangle((-30, -14), v_ini + 30, 33, color="#1e3a2f", alpha=0.35, zorder=0))
        ax.add_patch(Rectangle((v_fin, -14), self.cfg.longitud_corredor_m - v_fin + 30, 33, color="#1e3a2f", alpha=0.35, zorder=0))

        rio_poly = Polygon(
            [(780, -14), (960, -14), (1040, 19), (860, 19)],
            closed=True, color="#0284c7", alpha=0.35, zorder=0
        )
        ax.add_patch(rio_poly)
        ax.text(900, -11.5, "Río Otún", color="#7dd3fc", fontsize=9, ha="center", style="italic")

        # Etiquetas de sectores
        ax.text(260, 16.2, "DOSQUEBRADAS\n(Sector La Popa)", color="#e2e8f0", fontsize=10, fontweight="bold", ha="center")
        ax.text((v_ini + v_fin) / 2, 16.5, "VIADUCTO CÉSAR GAVIRIA TRUJILLO", color="#f8fafc", fontsize=11, fontweight="bold", ha="center")
        ax.text(1530, 16.2, "PEREIRA\n(Av. Ferrocarril / Centro)", color="#e2e8f0", fontsize=10, fontweight="bold", ha="center")

        # Calzada (2 carriles)
        ax.add_patch(Rectangle((0, 0), self.cfg.longitud_corredor_m, 8, color="#334155", zorder=1))
        ax.add_patch(Rectangle((v_ini, -0.7), v_fin - v_ini, 0.7, color="#94a3b8", zorder=2))
        ax.add_patch(Rectangle((v_ini, 8.0), v_fin - v_ini, 0.7, color="#94a3b8", zorder=2))
        ax.plot([0, self.cfg.longitud_corredor_m], [4, 4], color="#facc15", linestyle="--", linewidth=1.2, alpha=0.8, zorder=2)

        # Pilones y tirantes del Viaducto
        for px in (760, 1040):
            ax.plot([px, px], [8.7, 15.0], color="#e2e8f0", linewidth=4.5, zorder=4)
            ax.plot([px, px], [-0.7, -5.0], color="#cbd5e1", linewidth=3.5, alpha=0.7, zorder=4)
            for dx in (-150, -110, -70, -35, 35, 70, 110, 150):
                ax.plot([px, px + dx], [14.8, 8.4], color="#cbd5e1", linewidth=0.7, alpha=0.55, zorder=3)

        # Sensor virtual de aforo
        ax.axvline(self.sim.pos_sensor_m, ymin=0.40, ymax=0.72, color="#38bdf8", linestyle=":", linewidth=1.6, zorder=3)
        ax.text(self.sim.pos_sensor_m, -3.5, "Sensor Aforo", color="#38bdf8", fontsize=8, ha="center")

        # Paraderos de transporte público
        for pos_par in self.cfg.paraderos_m:
            ax.add_patch(Rectangle((pos_par - 12, -2.2), 24, 1.8, color="#10b981", alpha=0.7, zorder=2))
            ax.text(pos_par, -4.5, "Paradero", color="#6ee7b7", fontsize=7.5, ha="center")

        # Cierre de carril (si aplica)
        if self.cfg.cierre_carril:
            c_cerr, x_ini, x_fin = self.cfg.cierre_carril
            y_c = 0.2 if c_cerr == 0 else 4.2
            ax.add_patch(Rectangle((x_ini, y_c), x_fin - x_ini, 3.6, color="#ef4444", alpha=0.45, hatch="///", zorder=3))
            ax.text((x_ini + x_fin) / 2, y_c + 1.8, "OBRA / CIERRE", color="#fecaca", fontsize=8, fontweight="bold", ha="center", va="center", zorder=5)

        # Leyenda de tipos de vehículos
        leyenda_x = 30
        ax.add_patch(Rectangle((leyenda_x, -12.5), 25, 1.8, color="#2563eb"))
        ax.text(leyenda_x + 32, -11.6, "Carro", color="#e2e8f0", fontsize=8.5, va="center")
        ax.add_patch(Rectangle((leyenda_x + 160, -12.2), 16, 1.2, color="#f59e0b"))
        ax.text(leyenda_x + 183, -11.6, "Moto", color="#e2e8f0", fontsize=8.5, va="center")
        ax.add_patch(Rectangle((leyenda_x + 310, -12.6), 36, 2.0, color="#10b981"))
        ax.text(leyenda_x + 354, -11.6, "Transporte Público", color="#e2e8f0", fontsize=8.5, va="center")

    def _inicializar_elementos_dinamicos(self) -> None:
        ax = self.ax_via

        self.coleccion_vehiculos = PatchCollection([], zorder=6)
        ax.add_collection(self.coleccion_vehiculos)

        self.luces_semaforo = []
        for sem in self.cfg.semaforos:
            ax.plot([sem.posicion_m, sem.posicion_m], [0, 8], color="#94a3b8", linewidth=1.0, alpha=0.5, zorder=2)
            luz_pt = ax.scatter([sem.posicion_m], [10.3], s=110, c=["#22c55e"], edgecolors="white", linewidths=1.0, zorder=7)
            ax.text(sem.posicion_m, 12.2, sem.nombre, color="#e2e8f0", fontsize=7.8, ha="center")
            self.luces_semaforo.append((sem, luz_pt))

        self.cebras_patches: List[Tuple[PasoPeatonal, Rectangle]] = []
        for paso in self.sim.pasos_peatonales:
            rect = Rectangle((paso.posicion_m - 6, 0), 12, 8, color="#f8fafc", alpha=0.18, zorder=3)
            ax.add_patch(rect)
            self.cebras_patches.append((paso, rect))

        self.texto_hud = ax.text(
            0.01, 0.96, "", transform=ax.transAxes,
            color="#f8fafc", fontsize=9.5, family="monospace", va="top",
            bbox=dict(boxstyle="round,pad=0.4", facecolor="#0f172a", edgecolor="#38bdf8", alpha=0.9),
            zorder=10
        )

        # Gráfica inferior de telemetría
        self.ax_tel.set_facecolor("#1e293b")
        self.ax_tel.set_xlim(0, self.cfg.duracion_s / 60.0)
        self.ax_tel.set_ylim(0, 60)
        self.ax_tel.set_xlabel("Minutos transcurridos desde las 6:00 a. m. (0 a 120 min)", color="#cbd5e1")
        self.ax_tel.set_ylabel("Velocidad prom. (km/h)", color="#38bdf8")
        self.ax_tel.tick_params(colors="#cbd5e1")
        self.ax_tel.grid(True, linestyle="--", alpha=0.25)

        self.ax_tel2.set_ylim(0, 140)
        self.ax_tel2.set_ylabel("Vehículos en el corredor", color="#f59e0b")
        self.ax_tel2.tick_params(axis="y", colors="#f59e0b")

        (self.linea_vel,) = self.ax_tel.plot([], [], color="#38bdf8", linewidth=2.0, label="Velocidad (km/h)")
        (self.linea_veh,) = self.ax_tel2.plot([], [], color="#f59e0b", linewidth=1.6, alpha=0.85, label="Vehículos en vía")

        self.ax_tel.set_title(f"Telemetría en Tiempo Real — {self.cfg.nombre}", color="#f8fafc", fontsize=10)

    def _actualizar_frame(self, _frame: int):
        for _ in range(self.pasos_por_frame):
            if not self.sim.paso():
                break

        patches = []
        colores = []
        escala_x = 2.2
        for v in self.sim.vehiculos:
            largo_vis = v.perfil.longitud_m * escala_x
            alto_vis = v.perfil.ancho_visual
            y_centro = 2.0 if v.carril == 0 else 6.0
            patches.append(Rectangle((v.posicion_m - largo_vis, y_centro - alto_vis / 2), largo_vis, alto_vis))
            colores.append(v.perfil.color)

        self.coleccion_vehiculos.set_paths(patches)
        self.coleccion_vehiculos.set_facecolor(colores)
        self.coleccion_vehiculos.set_edgecolor("#0f172a")
        self.coleccion_vehiculos.set_linewidth(0.4)

        mapa_col = {"VERDE": "#22c55e", "AMARILLO": "#eab308", "ROJO": "#ef4444"}
        for sem, luz_pt in self.luces_semaforo:
            est = sem.estado(self.sim.t_actual)
            luz_pt.set_facecolors([mapa_col[est]])

        for paso, rect in self.cebras_patches:
            if paso.tiempo_restante_s > 0:
                rect.set_facecolor("#f43f5e")
                rect.set_alpha(0.65)
            else:
                rect.set_facecolor("#f8fafc")
                rect.set_alpha(0.15)

        vel_kmh = (
            statistics.mean(v.velocidad_ms for v in self.sim.vehiculos) * 3.6
            if self.sim.vehiculos else 0.0
        )
        t_prom = (
            statistics.mean(v["tiempo_recorrido_min"] for v in self.sim.viajes_completados)
            if self.sim.viajes_completados else 0.0
        )
        self.texto_hud.set_text(
            f"Hora: {self.sim.formato_hora(self.sim.t_actual)} | "
            f"En vía: {len(self.sim.vehiculos):>3} | Cola Dosq.: {len(self.sim.cola_entrada):>3} | "
            f"Aforo Viaducto: {self.sim.volumen_acumulado:>4} | "
            f"Vel: {vel_kmh:>5.1f} km/h | T. Recorrido: {t_prom:>4.1f} min"
        )

        self.linea_vel.set_data(self.sim.hist_minutos, self.sim.hist_velocidad_kmh)
        self.linea_veh.set_data(self.sim.hist_minutos, self.sim.hist_vehiculos_via)
        if self.sim.hist_vehiculos_via:
            max_v = max(140, max(self.sim.hist_vehiculos_via) + 20)
            self.ax_tel2.set_ylim(0, max_v)

        return (self.coleccion_vehiculos, self.texto_hud, self.linea_vel, self.linea_veh)

    def iniciar(self) -> None:
        total_frames = (self.cfg.duracion_s // self.pasos_por_frame) + 1
        self.anim = FuncAnimation(
            self.fig,
            self._actualizar_frame,
            frames=total_frames,
            interval=50,
            blit=False,
            repeat=False,
        )
        plt.show()


# =============================================================================
# 4. SELECTOR DE ESCENARIOS TGS
# =============================================================================

def main() -> None:
    escenarios = {
        "1": ConfigViaducto(
            nombre="01_Viaducto_Base",
            descripcion="Flujo normal Dosquebradas -> Viaducto -> Pereira (6:00 a 8:00 a. m.).",
            semilla=42,
        ),
        "2": ConfigViaducto(
            nombre="02_Semaforo_Salida_Desajustado",
            descripcion="Semáforo en Salida Viaducto reducido a 26s en verde (efecto cuello de botella).",
            semilla=42,
            semaforos=[
                Semaforo("La Popa (Dosq.)", 420.0, verde_s=48, amarillo_s=4, rojo_s=28, desfase_s=0),
                Semaforo("Salida Viaducto", 1340.0, verde_s=26, amarillo_s=4, rojo_s=50, desfase_s=18),
                Semaforo("Ingreso Pereira", 1680.0, verde_s=42, amarillo_s=4, rojo_s=34, desfase_s=32),
            ],
        ),
        "3": ConfigViaducto(
            nombre="03_Cierre_Carril_en_Viaducto",
            descripcion="Cierre de carril izquierdo sobre el Viaducto (900m-1100m) y lluvia (estado_via=0.8).",
            semilla=42,
            estado_via=0.80,
            cierre_carril=(1, 900.0, 1100.0),
        ),
    }

    print("\n=== SIMULADOR 2D: VIADUCTO CÉSAR GAVIRIA TRUJILLO (PEREIRA - DOSQUEBRADAS) ===")
    for k, cfg in escenarios.items():
        print(f"  [{k}] {cfg.nombre}: {cfg.descripcion}")

    opcion = input("\nElige el escenario a animar (1, 2 o 3) [Enter = 1]: ").strip() or "1"
    cfg_elegida = escenarios.get(opcion, escenarios["1"])

    sim = SimuladorViaducto(cfg_elegida)
    animador = AnimadorViaducto2D(sim, pasos_por_frame=5)
    animador.iniciar()

    sim.exportar_documentacion(Path("resultados_viaducto_2d"))


if __name__ == "__main__":
    main()