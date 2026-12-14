# AloKid · Cuidado infantil por horas

Prototipo local para la Unidad 3 de Proyecto Integrado de INACAP. Las familias de Iquique y Alto Hospicio buscan cuidadoras, reservan un horario y siguen el servicio hasta calificarlo. La cuidadora administra su agenda y administración revisa antecedentes y atiende alertas.

**Simulación educativa.** Usa identidades, antecedentes e imágenes ficticias. No ingreses datos de niños, tarjetas reales ni documentos personales. Ningún botón cobra dinero, acredita la idoneidad de una persona ni contacta a emergencias.

[Pruebas y criterios de evaluación](docs/PRUEBAS.md) · [Portada a 390 px](docs/evidencia/390/01-inicio.png) · [Recorrido en navegador](docs/recorrido.py)

![Portada de AloKid](docs/evidencia/1280/01-inicio.png)

## Instalación en Windows PowerShell

Usa Python 3.12 de 64 bits con el lanzador `py`. Abre PowerShell en la carpeta **AloKid**, donde están `manage.py` y `requirements.txt`. Si estás en su carpeta superior, ejecuta antes `Set-Location .\AloKid`. La instalación descarga los paquetes una sola vez. La aplicación funciona sin Internet ni claves externas.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
$env:ALOKID_DEMO = "1"
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed_demo
.\.venv\Scripts\python.exe manage.py seed_demo
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py test -v 2
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:3000
```

Abre [Inicio](http://127.0.0.1:3000/), [Ingresar](http://127.0.0.1:3000/ingresar/), [Reservas](http://127.0.0.1:3000/reservas/) o [Administración](http://127.0.0.1:3000/panel/). El servidor se detiene con Ctrl+C. Usa la misma dirección en todas las ventanas. Estas URL corresponden al equipo donde se ejecuta Django.

**Para volver a abrir el proyecto** en una consola nueva basta con ejecutar lo siguiente.

```powershell
$env:ALOKID_DEMO = "1"
.\.venv\Scripts\python.exe manage.py seed_demo
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:3000
```

En Linux o macOS, desde la misma carpeta, la primera instalación equivalente es la siguiente.

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
export ALOKID_DEMO=1
.venv/bin/python manage.py migrate
.venv/bin/python manage.py seed_demo
.venv/bin/python manage.py test -v 2
.venv/bin/python manage.py runserver 127.0.0.1:3000
```

## Cuentas ficticias y sesiones

Todas las cuentas de muestra usan la contraseña **`DemoAlo!35`**. En modo demo los botones de [acceso](http://127.0.0.1:3000/ingresar/) completan usuario y contraseña. Pulsa **Ingresar**. Cierra sesión desde el menú con tu inicial.

| Usuario | Identidad de prueba | Para qué sirve |
|---|---|---|
| `familia` | Valentina Soto | Solicitar, pagar, emitir códigos, seguir y calificar |
| `familia2` | Daniel López | Comprobar aislamiento de reservas y adjuntos. Tiene tres servicios históricos de ejemplo |
| `cuidadora` | Camila Torres | Cuidadora verificada en Iquique, $6.000 por hora |
| `pendiente` | Josefina Tapia | Revisar una ficha de Alto Hospicio. Parte oculta del directorio |
| `admin` | Paula Silva | Administrar fichas y atender alertas en `/panel/` |
| `isidora` | Isidora Rojas | Otra cuidadora verificada de Alto Hospicio |
| `fernanda` | Fernanda Díaz | Otra cuidadora verificada de Iquique |

Usa, por ejemplo, una ventana normal de Chrome para `familia`, una de incógnito para `cuidadora`, Edge para `admin` y una ventana InPrivate de Edge para `familia2`. Las pestañas de una misma sesión comparten cookies. Los avisos son internos. Después de actuar en otra ventana pulsa **Actualizar** en la reserva, o vuelve a abrir la campana.

## Guion de demostración

La semilla crea horarios de **08:00 a 20:00 durante los próximos siete días**. Imprime la fecha de mañana según `America/Santiago`. La segunda ejecución el mismo día mantiene las cantidades y conserva decisiones y reservas existentes.

1. **Buscar y solicitar.** En `familia` elige **Iquique, mañana, 10:00 a 12:00**. Pulsa **Buscar cuidadoras**, abre **Camila Torres** y revisa experiencia declarada, revisión ficticia, reseñas y horario. Usa **Enviar solicitud**.
2. **Aceptar.** En `cuidadora` abre **Mis reservas**, selecciona el turno de Valentina y pulsa **Aceptar solicitud**.
3. **Pagar.** En `familia` actualiza la reserva. Prueba **Simular rechazo** y comprueba que sigue aceptada. Luego **Simular aprobación**. El comprobante muestra $12.000 CLP, incluidos $1.800 de comisión al 15 %. El neto es $10.200.
4. **Iniciar.** La familia pulsa **Generar código de inicio**. La cuidadora actualiza, escribe los seis dígitos y pulsa **Validar PIN**. No recargues la respuesta de emisión para consultar el código. Si lo perdiste, entra otra vez a la reserva y genera uno nuevo.
5. **Adelantar y reportar.** Antes del primer bloque no se ofrece enviar un reporte. En la sesión de la cuidadora pulsa **Adelantar 45 minutos**, escribe un texto ficticio, elige [cuento.png](docs/cuento.png) y pulsa **Enviar reporte**. En la campana de la familia abre el aviso y revisa el archivo. Copia las direcciones de la reserva y del archivo a `familia2` para comprobar que ambas responden con 404.
6. **Levantar y atender una alerta.** Familia o cuidadora pulsa **Alerta de prueba**. En `admin` abre **Administración**, escribe la atención simulada y pulsa **Registrar atención**. Al actualizar la reserva aparece la respuesta junto al estado **Atendida**.
7. **Cerrar.** La familia genera el **código de cierre**. La cuidadora lo valida y la familia abre el resumen. Para mostrar QR en el mismo computador, la familia puede descargar el PNG y la cuidadora elegirlo en **Leer QR desde una foto o archivo**. El navegador lo interpreta localmente. Borra la descarga al terminar. También puedes realizar ambas etapas solo con PIN.
8. **Calificar.** Desde `familia` selecciona 1 a 5 estrellas y escribe un comentario ficticio. Revisa la reseña y el promedio en el perfil. La misma reserva no permite publicar otra vez.

**Para repetir**, escoge otro tramo libre, por ejemplo 12:00 a 14:00, o cambia el día. Para mostrar la garantía, cancela una segunda reserva pagada antes de iniciar. Abre **Cancelar reserva**, confirma y revisa el reembolso simulado del total. Para revisar antecedentes, en `admin` registra una nota y aprueba o rechaza a Josefina. Usa una cuenta nueva si quieres mostrar otra decisión. La cuidadora puede agregar o quitar intervalos desde **Disponibilidad**. No se quitan intervalos comprometidos con solicitudes o turnos abiertos.

## Abrir la misma instancia desde un celular

Ejecuta Django en el computador conectado a una red privada de confianza. Detén el servidor anterior con Ctrl+C. En PowerShell usa `ipconfig` para localizar la IPv4 del adaptador Wi-Fi y reemplaza la IP de ejemplo.

```powershell
ipconfig
$ip = "192.168.1.25"
$env:ALOKID_HOSTS = $ip
$env:ALOKID_DEMO = "1"
.\.venv\Scripts\python.exe manage.py runserver 0.0.0.0:3000
```

En el celular conectado a la misma Wi-Fi abre `http://192.168.1.25:3000/` con la IP real del computador. En el computador sigue funcionando `http://127.0.0.1:3000/`. Ambos comparten base y archivos, con sesiones independientes. `ALOKID_HOSTS` amplía los hosts permitidos con nombres o IP separados por comas, sin esquema ni puerto. No uses `*`. Si Windows lo solicita, permite Python solo en redes privadas. Revisa el aislamiento de clientes del router si no se conectan. No abras puertos hacia Internet. El servidor de desarrollo usa HTTP y credenciales públicas ficticias. Al terminar detén Django y ejecuta `Remove-Item Env:ALOKID_HOSTS -ErrorAction SilentlyContinue`.

## Configuración local y reglas

| Variable | Valor inicial | Efecto |
|---|---|---|
| `ALOKID_DEMO` | `0` | Solo `1` habilita accesos rápidos, inicio anticipado y adelanto de 45 minutos por servicio. El resto de las operaciones sigue siendo simulado |
| `ALOKID_COMMISSION` | `15` | Porcentaje entero de 0 a 100 para nuevas solicitudes. Ejemplo en PowerShell, `$env:ALOKID_COMMISSION = "20"` antes de iniciar Django |
| `ALOKID_DB` | `db.sqlite3` | Ruta opcional para ensayar con otra base. Ejecuta migraciones y semilla en ella |
| `ALOKID_PRIVATE` | `private/` | Directorio de adjuntos fuera de los archivos estáticos |
| `ALOKID_SECRET_KEY` | Se genera en `.private-key` | Secreto local aleatorio de Django. No versionarlo ni compartirlo |

Django lee el entorno del proceso. No requiere archivo `.env`. Al desactivar el modo demo se conservan las cuentas previamente creadas por `seed_demo`. Reserva el comando para datos de prueba. `DEBUG` está desactivado. La instalación local incluye WhiteNoise para los estáticos.

- **Dinero y estados.** El servidor calcula el total según la tarifa y duración real en minutos. Redondea a pesos con mitades hacia arriba, calcula la comisión incluida y guarda los cinco valores históricos. Las transiciones se concentran en [care/services.py](care/services.py). El camino normal pasa por solicitada, aceptada, confirmada, en curso y finalizada. Un pago rechazado permite reintento. Un rechazo de la solicitud es definitivo.
- **Concurrencia.** SQLite usa transacciones `IMMEDIATE` para obtener el turno de escritura antes de comprobar el intervalo. Se revalida la disponibilidad al solicitar, aceptar y pagar. Los intervalos se consideran semiabiertos, por lo que un fin a las 12:00 permite otro inicio a las 12:00. Un índice único parcial protege el cobro exitoso. Los reintentos reciben el comprobante original. El diseño está pensado para carga local reducida.
- **Autorizaciones.** Solo la familia titular emite y solo la cuidadora asignada valida. El PIN y el token QR tienen verificadores HMAC-SHA256 ligados a la reserva, etapa y método. Comparten diez minutos reales de vigencia, cinco intentos y un solo uso. Reemitir invalida la pareja previa. El adelanto afecta al reloj de reportes y cierre de esa reserva. Sin modo demo el inicio se limita al horario reservado.
- **Privacidad.** Los reportes admiten JPG o PNG de hasta 3 MiB y 8 megapíxeles. Se recodifican como PNG sin metadatos con nombre aleatorio. Solo sus dos participantes pueden leerlos. Administración ve el recuento de reportes y puede atender incidencias. Se conservan las horas programadas y efectivas por separado. Una reserva solo admite una valoración.
- **Interfaz.** El diseño anterior no estaba disponible. Se reconstruyó con crema `#fffdf8`, verde de acción `#08795a`, tinta `#143d34` y rojo `#b52e35` para alertas y errores. El selector nativo puede adoptar el idioma del dispositivo durante la edición. Fuera de edición se muestran día, mes, año y hora de 24 horas. Las ilustraciones son SVG originales. Se incluyen localmente Nunito y DM Sans de Fontsource 5.3.1, iconos Lucide 1.91.0 y jsQR 1.4.0 con [sus licencias](care/static/care/vendor/).

## Repetir las pruebas de navegador

La suite de Django no necesita navegador. El ensayo opcional crea dos reservas y adjuntos, por lo que conviene usar una base aislada. Usa dos consolas PowerShell en la carpeta del proyecto. La primera crea una carpeta nueva por ejecución y deja el servidor en el puerto 3050.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-browser.txt
.\.venv\Scripts\python.exe -m playwright install chromium
$ensayo = New-Item -ItemType Directory -Path (Join-Path $env:TEMP ("alokid-" + [guid]::NewGuid()))
$env:ALOKID_DB = Join-Path $ensayo.FullName "prueba.sqlite3"
$env:ALOKID_PRIVATE = Join-Path $ensayo.FullName "adjuntos"
$env:ALOKID_DEMO = "1"
$env:ALOKID_COMMISSION = "15"
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed_demo
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:3050 --noreload
```

En la segunda consola ejecuta el recorrido. Guarda capturas y resultados JSON por ancho en `evidencia-local/`. Para repetir en la misma base puedes agregar `--days 2` si esos horarios siguen libres.

```powershell
.\.venv\Scripts\python.exe docs\recorrido.py --base http://127.0.0.1:3050 --output evidencia-local
```

## De la implementación local a la propuesta de la Unidad 2

| Implementado y probado aquí | Evolución pendiente |
|---|---|
| Vistas y formularios Django, plantillas, servicios Python | Exponer las mismas operaciones a un cliente adicional mediante Django REST Framework con serializadores, permisos por objeto y pruebas de API |
| Django Auth, sesiones, CSRF, perfiles y roles locales | Integrar Supabase Auth, validar tokens en el servidor y asociar su identificador con el perfil local |
| Django ORM, migración y SQLite relacional | Migrar y validar en PostgreSQL. Añadir exclusión de rangos por cuidadora y probar bloqueos y concurrencia con varios procesos |
| Archivo privado local y FK de reporte a reserva | Migrar a un bucket privado de Supabase Storage con políticas de acceso, validación y enlaces temporales |

No se desplegó infraestructura remota, almacenamiento en nube ni base de datos no relacional. La carpeta de adjuntos es un sistema de archivos local. El prototipo no certifica cumplimiento productivo ni realiza verificaciones, pagos o atención de emergencias reales.
