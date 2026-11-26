# Simulador de Tráfico Vehicular: Pereira – Dosquebradas (Enfoque TGS)

Simulador microscópico de tráfico con visualización 2D en tiempo real diseñado para replicar y documentar el comportamiento de la movilidad en el corredor **Dosquebradas → Viaducto César Gaviria Trujillo → Pereira** bajo el enfoque de la **Teoría General de Sistemas (TGS)**.

**Integrantes del proyecto:** Juan José Loaiza · Juan Felipe Gómez Zuluaga · Wilson Andrés Henao

---

## 1. ¿De qué trata el simulador?

Este proyecto modela el tráfico vehicular no como una simple acumulación de vehículos, sino como un **sistema interdependiente** donde un cambio en cualquiera de sus partes altera el comportamiento global.

### Delimitación del experimento
* **Corredor vial:** tramo de 1.800 metros en sentido **Dosquebradas (Sector La Popa) → Viaducto César Gaviria Trujillo → Pereira (Av. Ferrocarril / Centro)**.
* **Franja horaria:** de **6:00 a. m. a 8:00 a. m.** (7.200 segundos simulados), reflejando el pico matutino de desplazamientos laborales y académicos.

### Elementos del sistema modelados
1. **Vehículos:** carros (azul), motos (naranja) y transporte público (verde), cada uno con tamaño, velocidad máxima, aceleración, distancia de seguridad y capacidad de cambio de carril propias.
2. **Vías:** corredor de 2 carriles con representación del Viaducto sobre el río Otún, estado de la vía (condiciones óptimas o lluvia/deterioro), paraderos y posibles cierres de carril por obras.
3. **Señalización:** semáforos programables con ciclos de verde, amarillo y rojo ubicados en puntos estratégicos (*La Popa*, *Salida Viaducto* e *Ingreso Pereira*).
4. **Personas:** decisiones de conductores (cambios de carril y vacilación aleatoria al acelerar), abordaje/descenso de pasajeros en transporte público y cruces peatonales dinámicos.

### Variables de observación medidas
* **Cantidad de vehículos (volumen):** conteo en el sensor virtual ubicado en el centro del Viaducto (discriminado por tipo cada 5 minutos).
* **Velocidad de desplazamiento:** velocidad promedio instantánea y global en km/h.
* **Tiempo de recorrido:** duración total del viaje y tiempo detenido en semáforos o congestión para cada vehículo.

### Visualización 2D y control interactivo
La interfaz gráfica muestra el movimiento de los vehículos sobre el Viaducto, el cambio de luces de los semáforos, la activación de pasos peatonales, una gráfica de telemetría en vivo y un botón de **Pausar / Reanudar** para inspeccionar momentos clave o tomar capturas para el informe.

---

## 2. Requisitos previos

Antes de empezar, asegúrate de tener instalado en tu computador:
* **Python 3.8 o superior** ([descargar Python](https://www.python.org/downloads/)).
* **Git** ([descargar Git](https://git-scm.com/downloads)).

Puedes verificar si ya los tienes abriendo una terminal (CMD, PowerShell o Bash) y ejecutando:

```bash
python --version
git --version
```

---

## 3. Cómo clonar el repositorio (Paso a paso)

1. Abre la terminal en la carpeta donde quieras guardar el proyecto.
2. Ejecuta el comando de clonación reemplazando `<URL_DEL_REPOSITORIO>` por el enlace real de tu repositorio (por ejemplo, en GitHub):

```bash
git clone <URL_DEL_REPOSITORIO>
```

3. Ingresa a la carpeta del proyecto recién descargada:

```bash
cd <NOMBRE_DE_LA_CARPETA>
```

---

## 4. Instalación de dependencias (Paso a paso)

El simulador solo requiere la librería `matplotlib` para renderizar la animación 2D y las gráficas en tiempo real. Se recomienda usar un entorno virtual para mantener tu instalación limpia.

### Paso 1: Crear un entorno virtual (opcional pero recomendado)
```bash
python -m venv venv
```

### Paso 2: Activar el entorno virtual
* **En Windows (PowerShell):**
  ```powershell
  .\venv\Scripts\Activate.ps1
  ```
* **En Windows (CMD):**
  ```cmd
  venv\Scripts\activate.bat
  ```
* **En macOS / Linux:**
  ```bash
  source venv/bin/activate
  ```

### Paso 3: Instalar `matplotlib`
```bash
pip install matplotlib
```

---

## 5. Cómo ejecutar el simulador (Paso a paso)

1. Con la terminal ubicada dentro de la carpeta del proyecto (y el entorno virtual activo, si lo creaste), ejecuta el simulador 2D:

```bash
python simulador_viaducto_2d.py
```

2. En la consola aparecerá el menú con los **3 escenarios sistémicos** (todos usan la misma semilla aleatoria `semilla=42` para garantizar que los cambios observados se deban únicamente a la variable modificada):
   * `[1] 01_Viaducto_Base`: flujo normal de 6:00 a. m. a 8:00 a. m.
   * `[2] 02_Semaforo_Salida_Desajustado`: reducción del tiempo en verde en el semáforo de salida del Viaducto (alteración en **señalización**).
   * `[3] 03_Cierre_Carril_en_Viaducto`: cierre de 200 metros en el carril izquierdo sobre el puente más reducción de velocidad por lluvia (alteración en **vías y entorno**).

3. Escribe el número del escenario (`1`, `2` o `3`) y presiona **Enter**.

4. Se abrirá la ventana interactiva 2D:
   * En la **parte superior** verás el corredor con los carros (azul), motos (naranja), transporte público (verde), semáforos y cebras peatonales.
   * En la **esquina superior izquierda** verás el panel de métricas en vivo (hora, vehículos en vía, cola en Dosquebradas, aforo en el Viaducto, velocidad promedio y tiempo de recorrido).
   * En la **esquina superior derecha** encontrarás el botón **Pausar / Reanudar** para detener o continuar la simulación en cualquier momento.
   * En la **parte inferior** verás la gráfica de telemetría en tiempo real (velocidad promedio vs. cantidad de vehículos en el corredor).

5. Cuando termine la simulación de 2 horas (o cuando cierres la ventana), el programa exportará automáticamente todos los datos recolectados.

---

## 6. Documentación y archivos generados

Al finalizar cada ejecución, se crea una carpeta dentro de `resultados_viaducto_2d/<nombre_del_escenario>/` con tres archivos listos para el análisis y el informe académico:

* **`metadata.json`**: ficha técnica completa con todos los parámetros usados en la corrida (semáforos, demanda, estado de la vía, semilla) y el resumen general de resultados.
* **`series_tiempo_5min.csv`**: tabla con el registro cada 5 minutos del volumen total y por tipo de vehículo, velocidad promedio, vehículos en el corredor y cola de entrada (se puede abrir directamente en Excel).
* **`viajes_completados.csv`**: registro individual de cada vehículo que cruzó el corredor, con hora de entrada, hora de salida, tiempo de recorrido, tiempo de espera y velocidad media.

---

## 7. Cómo personalizar los experimentos

Si deseas probar nuevos escenarios o ajustar la velocidad de reproducción, abre `simulador_viaducto_2d.py` y edita en la función `main()`:

* **Velocidad de la animación:** cambia el parámetro `pasos_por_frame=5` (por ejemplo, usa `1` o `2` para verlo más lento y detallado, o `10` para avanzar más rápido).
* **Nuevos escenarios TGS:** agrega una nueva entrada en el diccionario `escenarios` modificando parámetros de `ConfigViaducto` como `proporcion_vehiculos`, `demanda_pico_vh`, `estado_via`, `cierre_carril` o los tiempos de `Semaforo`, manteniendo `semilla=42` para comparar resultados de forma justa.