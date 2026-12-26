# AlexClash 4.5 experimental · Windows con .NET Framework 4.8

## Entrenamiento de la política 4.5
Esta versión conserva la red recurrente 4.4 y actualiza la tabla Q con 800.000 enfrentamientos de autojuego en un simulador abstracto de dos carriles. Cada partida termina al caer una torre o tras 60 turnos, puntuando la torre más débil. Las cartas se representan por rol y coste. La prueba compara las tablas aisladas, sin visión, dispositivo ni red recurrente. No mide resultados en el juego.

Reproducción en Linux desde esta carpeta, con GCC y Python 3

```sh
g++ -std=c++17 -O3 entrenamiento45.cpp -o train
./train > entrenamiento45.txt
python3 evaluar45.py > resultados45.txt
```

El primer comando de ejecución genera politicas45.tsv. El evaluador elige la mezcla de la tabla final y el promedio de 800 cortes según el menor margen de victorias de los tres rivales en validación. La prueba independiente usa otras semillas. Cada comparación directa usa 5.000 repartos con intercambio de lados. Para compilar en Windows usa build.cmd. Las instrucciones anteriores a 4.5 son históricas. Ejecutar refuerzo.py directamente sobrescribe la política con la versión previa.

## Entrenamiento 4.4
La versión 4.4 reemplaza la tabla y los pesos de 4.3. Ejecuta python refuerzo.py y python ajustar44.py (NumPy 2.3.5) desde la carpeta del proyecto para reproducir ambos entrenamientos antes de compilar. Los archivos politica43.txt y pesos43.txt son las referencias congeladas. Los registros están en entrenamiento44.txt y red44.txt. Las comparaciones son de componentes aislados: autojuego simplificado de dos carriles y utilidad de cartas sintéticas. No miden victorias del EXE en Android.

## Combate 4.3
Activa detección automática, estrategia e IA local. La capa táctica compara las respuestas defensivas que quedarían tras cada gasto. Estima el próximo carril por secuencias recientes y prioriza la torre vulnerable ante presión simultánea. El tiempo se estima desde la primera observación de arena en el modo estándar (doble a 120 s, prórroga a 180 s y triple a 240 s). Entrar tarde o jugar modos especiales puede alterar estas estimaciones. Se conservan los pesos de la 4.2. Las pruebas sintéticas verifican reglas de decisión, no un porcentaje de victorias.

Extrae todo el ZIP. Abre AlexClash.exe. Los apartados locales funcionan sin licencia. El EXE compila los archivos C# indicados en build.cmd e incorpora vision.bin y Marca.png. No ejecuta los scripts de archivo de RAID ni sus módulos nativos.

## Control
Conecta un Android autorizado por ADB en vertical 9:16. En Android / ADB selecciona adb.exe si no se detecta. Comprueba la captura. Iniciar bot puede enviar órdenes al juego. Activa Batalla y Volver solo si deseas navegación. Escape detiene el lector con la ventana activa. El límite diario del panel cuenta resultados detectados en UTC, no intentos. Parar al terminar impide iniciar otra partida desde el panel y espera a detectar un resultado. La ventana avanzada de ADB tiene controles independientes.

En Más opciones la clasificatoria requiere seleccionar antes el modo en el teléfono y enseñar el botón de inicio desde Android / ADB con detección desactivada y tipo Clasificatoria. Marca un detalle exclusivo del botón en el menú del modo elegido. No identifica por sí sola la liga. Para variantes de idioma enseña Batalla, Volver y Ganador ES en el texto del ganador. No es OCR universal. Los toques de espera y el emote son opcionales para la disposición 9:16 y pueden fallar. Ante un posible gasto de gemas el lector se pausa. No reinicia desafíos de pago. Para Discord Rich Presence inicia Discord de escritorio y define la variable de entorno ALEXCLASH_DISCORD_ID con tu ID público de aplicación de Discord antes de abrir AlexClash. Activa Discord solo si quieres compartir el estado de sesión.

## API opcional
Edita Player TAG en Control. En Batallas pulsa Actualizar e introduce una clave de https://developer.clashroyale.com válida para tu IP. La clave se usa en memoria, no se guarda en el perfil. Alternativamente define ALEXCLASH_API_TOKEN antes de iniciar. No compartas tu clave. La consulta de Trofeos o Batallas actualiza ambas vistas. Las batallas muestran el primer jugador de cada lado. Las imágenes se consultan en el CDN oficial con texto de respaldo.

Ranking permite filtrar por nombre o TAG, región global o ID numérico de ubicación y trofeos o Camino de leyendas. Mazos reúne tus formaciones y las rivales de las partidas consultadas. Actualizar meta consulta los mazos actuales de hasta ocho jugadores del ranking seleccionado, no estadísticas globales. Copiar al juego abre un enlace oficial que debes confirmar en un dispositivo compatible. Simular mazo carga ocho cartas con costes disponibles en el simulador local. No cambia los pesos de la red. Con la API sin configurar, el ranking muestra días locales y las batallas muestran resultados estimados. Los datos remotos dependen de disponibilidad, permisos y límites de la API.

La automatización puede infringir las reglas del juego y causar sanciones. No se han verificado partidas reales, servicios externos ni el porcentaje de victorias.

## Cambios de la 4.0

En Android / En vivo, con detección automática, estrategia e IA activadas, se ajusta el valor de cada carta mediante una tabla aprendida por refuerzo. La tabla representa 108 estados y cuatro acciones. La aplicación sigue usando la red recurrente y los filtros de coste y reconocimiento. Los fallos al capturar se reintentan dos veces sin repetir órdenes de entrada.

La memoria agrupa hasta ocho firmas de color de posibles oleadas que llegan a la mitad propia. Cuenta tendencias por carril y predice el grupo siguiente solo tras dos transiciones y mayoría. No asigna nombres de tropas. El elixir rival es una aproximación gruesa que comienza en cinco, supone un gasto de tres o cinco por entrada y estima la regeneración desde la primera detección. Puede desviarse por hechizos, agrupaciones, tropas no visibles y cambios de fase. Los mazos propios se clasifican por coste medio observado en rápidos, mixtos y pesados. No hay modelos específicos para cada combinación.

Ejecuta python refuerzo.py para reproducir el entrenamiento con semilla fija y generar Politica.cs. Después compila con build.cmd. El entorno de dos carriles tiene rotación de ocho cartas, regeneración, daño y defensa simplificados, y termina al caer una torre o tras 60 turnos. En la evaluación de la política aislada se conoce el elixir simulado. En Android solo se estima. Los resultados de autojuego.txt no evalúan el programa completo. No se han realizado pruebas reales en Windows ni Android.

Ejecuta AlexClash.exe. El simulador funciona solo. Android / En vivo requiere Android Platform Tools y un único dispositivo o emulador autorizado en ADB. No carga módulos externos de RAID. Versión experimental sin verificación en Windows ni en partida. La automatización puede infringir las reglas del juego y provocar sanciones.

## Inicio automático

Abre Clash Royale en un único Android autorizado por ADB, en vertical 9:16, preferiblemente 900 × 1600. En AlexClash pulsa Android / En vivo e Iniciar automático. No tienes que marcar coordenadas ni enseñar cartas. El EXE busca ADB en Platform Tools, PATH y algunas instalaciones de emuladores. No instala controladores ni habilita la depuración. Si ADB no está instalado o autorizado, la conexión no funcionará.

El modo predeterminado reconoce cartas mediante un clasificador integrado. Asigna costes y roles por catálogo, busca la barra de elixir por color e intenta leer la vida por zonas. Exige dos cartas identificadas y barra legible. Busca Batalla y Volver en plantillas de dos capturas consecutivas. Si no identifica la pantalla espera y tras 20 intentos para. Esc detiene las órdenes con la ventana activa. Cambios de interfaz, cofres, ventanas emergentes y modos especiales pueden interrumpir el ciclo. No se han probado partidas reales.

El archivo vision.bin está integrado en AlexClash.exe. Para regenerarlo con NumPy y Pillow usa vision.py con la carpeta app original que contiene el catálogo, imágenes y plantillas. El conjunto de evaluación contiene nuevas transformaciones sintéticas de las mismas ilustraciones. Se comparan nombres base sin distinguir las evoluciones. Se aceptaron 7191 de 7200 muestras, con 7191 aciertos y 9 abstenciones. El ensayo no mide la precisión en capturas reales.

## Modo manual opcional

Desmarca Detección automática para usar el procedimiento siguiente.

1. Abre el juego en formato vertical 9:16, preferentemente 900 × 1600. Selecciona adb.exe de [Platform Tools](https://developer.android.com/tools/releases/platform-tools). Si no aparece la captura, comprueba que adb devices muestre un único equipo en estado device.
2. En una partida de práctica actualiza la captura. En Referencia pulsa un detalle fijo exclusivo de la arena, con contraste y alejado de animaciones o cifras variables. Una referencia basta.
3. En Carta elige el rol y el coste antes de pulsar una de las cuatro cartas disponibles y luego el destino. Repite para cada carta. Actualiza la captura para registrar nuevas manos. Usa cartas a color. Los ejemplos antiguos sin coste solo sirven en el modo clásico.
4. Opcionalmente actualiza la captura en el menú y marca Batalla sobre el texto del botón. Haz lo mismo para Volver en resultados. Activa la casilla solo si deseas iniciar y repetir partidas. Evita botones de compras. El reconocimiento visual puede equivocarse.
5. Pulsa Iniciar automático. Esc en esta ventana o Detener cancela futuras órdenes. Una orden ya enviada puede completarse. El programa verifica el juego en primer plano y para tras 20 capturas sin coincidencia o tres órdenes idénticas seguidas.

Los ejemplos se almacenan en %LOCALAPPDATA%\AlexClash\aprendizaje.txt. Borra y vuelve a enseñar al cambiar de tema o dispositivo.

El flujo de navegación sigue la descripción de fuentes/app/icebow/src/clashrl/play.py. Las posiciones proceden de test_idle_taps.py. El reconocimiento usa vecinos cercanos sobre muestras RGB. No se integraron pesos de la CNN, entrenamiento por refuerzo, ni los módulos nativos de RAID. El respaldo es solo para consulta.

## Simulador

## Uso

Edita las ocho cartas y sus costes y pulsa Reiniciar. Pulsa Iniciar para jugar manualmente o activa la simulación automática. Durante tres minutos el motor acumula elixir con un límite de diez y duplica su ritmo en el último minuto. El modo automático intenta jugar cada tres segundos, priorizando las cartas baratas salvo cuando tiene al menos ocho de elixir.

Guarda la sesión como texto. Copia la última línea en el analizador para obtener una mano y una cola compatibles con las jugadas. El análisis considera el orden, no el tiempo ni los costes.

## Fuentes

Motor.cs adapta deal_order de [royale_env.py](fuentes/app/pipeline/royale_env.py) y añade la simulación local. AlexClash.cs contiene la interfaz. Para compilar usa build.cmd desde la consola de desarrollador de Visual Studio con .NET Framework 4.8. Para comprobar el motor ejecuta csc Motor.cs Decision.cs Estrategia.cs Torres.cs Red.cs Pesos.cs Rendimiento.cs LecturaRival.cs Politica.cs Pruebas.cs /out:Pruebas.exe y después Pruebas.exe < NUL.

Los [71 scripts originales](fuentes/app) y el [inventario](fuentes/Modulos-compilados.txt) son material de referencia. Los binarios originales del respaldo son extensiones de Python 3.12 para Windows x64. No forman parte del motor local. No incluyen los modelos ni todas las dependencias de RAID.

## Estrategia en vivo 3.1

En Android, antes de iniciar, selecciona Inicio barra y marca el borde izquierdo de la barra de elixir. Selecciona Fin barra y marca el derecho a la misma altura, centrado verticalmente en la franja morada. Evita números y bordes. Guarda cada carta con rol Ataque, Defensa o Ciclo, su coste y una posición válida. Para las defensas usa puntos que también sean válidos al reflejarlos hacia el otro carril. Puedes desmarcar Estrategia para usar el clasificador de la versión 3.0.

El motor estima el elixir por color y busca franjas rojas en la mitad propia como señal de presión. Prioriza defender el carril amenazado. Tras ordenar una defensa puede contraatacar por ese lado durante 8,5 segundos si desaparece la presión. En calma espera seis unidades de elixir y procura conservar dos. El simulador local conserva sus reglas sencillas anteriores.

El motor no identifica tipos de tropas ni elixir rival. Una franja de color puede dar falsos positivos. No confirma que el juego haya aceptado la orden. La estrategia es original y experimental. Las pruebas de lógica usan datos sintéticos. No se han verificado partidas reales.

## Vida de las torres · 3.2

En Android / En vivo, pulsa Actualizar captura durante una partida. En el menú de enseñanza selecciona Vida · Rival izquierda. Arrastra sobre las cifras blancas dejando un margen de uno o dos píxeles, sin incluir barra, nivel ni iconos. Repite para la derecha y, si quieres, para las otras cuatro torres cuando sus números sean visibles. El clic derecho quita la zona seleccionada. Se guardan en %LOCALAPPDATA%\AlexClash\torres.txt, independientemente de los ejemplos de cartas.

Comprueba los valores bajo la imagen. El lector compara formas a tres umbrales de luminosidad. Un guion indica lectura desconocida, no destrucción. Los dígitos unidos, pequeños o tapados pueden provocar errores. En automático se necesita una referencia de batalla. Con estrategia activa, si ambas laterales rivales repiten sus valores en dos capturas, el ataque ordinario prioriza la más débil reflejando el destino. No cambia defensa ni contraataque. No se activa un remate automático con hechizos.

## IA local 3.3

La red está activa por defecto en Android / En vivo con Estrategia e IA local marcadas. Solo el modo manual requiere los ejemplos anteriores. Las torres son opcionales. No hay que entrenar en el dispositivo. Para comparar con las reglas anteriores desmarca solo IA local. La simulación de escritorio conserva su motor básico.

Red.cs usa tres observaciones de presión por carril, coste, rol, elixir, oportunidad de contraataque y presencia de una torre más débil confirmada. Una transformación compartida de 16 canales (convolución temporal de tamaño 1) alimenta una LSTM de 16 unidades y una salida de utilidad por carta. Se reinicia la ventana al perder la referencia de batalla. Las reglas de reconocimiento, coste y destino limitan las acciones. La red puede esperar si ninguna jugada supera cero. La red no interpreta píxeles directamente.

Entrenamiento supervisado en Python con NumPy mediante python entrenar.py. Regenera Pesos.cs y paridad.txt. Ejecuta build.cmd después para incluir los pesos. El test de paridad compara 64 inferencias C# con las de Python. El entrenamiento usa 140 000 manos sintéticas y la evaluación otras 20 000 con distinta semilla. metricas.txt compara utilidad media bajo la misma función diseñada para premiar daño, cobertura y reserva. Supone reconocimiento perfecto. No hay simulación del rival, partidas completas, pesos de RAID ni medición de victorias. Estos resultados no predicen la tasa de victorias en Android.

## Versión 3.5

La red considera la reserva para responder a una amenaza en el siguiente turno. Con 254 792 acciones válidas de entrenamiento y 20 000 manos sintéticas de evaluación, el valor medio de la 3.4 fue 1,8660 y el de la 3.5 fue 1,9045 bajo la nueva función. No comparar con métricas anteriores calculadas con otra fórmula. La visión usa cuatro prototipos por variante. Para reproducir las comparaciones ejecuta los scripts desde el repositorio con historial disponible hasta 14a49d8. La prueba de visión se basa en ilustraciones transformadas, no en capturas del juego.

Con detección automática y estrategia activas, ciertos hechizos de área se reservan para amenazas visibles y apuntan cerca de la franja roja detectada. Es una aproximación por color. Se adaptan comportamientos de las pruebas de navegación de L70: pausar ante posibles avisos de gemas, actualización, desconexión o sesión simultánea y repetir tras resultados claros salvo cada cuarta victoria de la sesión. No se garantiza detectar todos los avisos. La automatización puede conllevar sanciones.

El registro local se guarda en %LOCALAPPDATA%\AlexClash\partidas-4.0.csv. El porcentaje estimado es V/(V+D). Solo se contabilizan finales de arena detectados dos veces seguidas. Se estima quién ganó por la posición del cartel inglés Winner. Lecturas contradictorias o ausentes se registran como dudosas y se excluyen del cálculo. Las partidas cuyo final no se detecta quedan fuera del registro. Revisa los resultados con el historial del juego, especialmente en otros idiomas.
