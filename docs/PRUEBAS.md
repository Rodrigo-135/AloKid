# AloKid · Verificación de la Unidad 3

**Ejecución del 14 de diciembre de 2026.** Pasaron **32 de 32 pruebas Django** y **23 controles por cada uno de los dos anchos** en navegador. El recorrido usó turnos consecutivos del 15 de diciembre. Se partió de una base vacía y se trabajó con datos ficticios en una instancia separada de la destinada a la presentación.

## Cobertura de criterios

Se usa la correspondencia con los seis criterios indicada en el encargo. El documento presenta evidencia técnica y no asigna una calificación académica.

| Criterio | Comprobación | Resultado y evidencia |
|---|---|---|
| 3.1.1 Interfaces | Recorrido de familia, cuidadora y administración, etiquetas, foco y adaptación | 390 × 844 y 1280 × 900 en Chromium. Sin desborde horizontal en los 46 controles. [Móvil](evidencia/390/resultados.json) · [Escritorio](evidencia/1280/resultados.json) |
| 3.1.2 Datos | Modelo relacional, migración, persistencia, claves foráneas, restricciones y archivos privados | Integridad SQLite correcta, cero referencias huérfanas, duplicados rechazados, dos adjuntos persistidos con acceso restringido. [Consulta posterior](evidencia/sqlite.txt) |
| 3.1.3 Programación segura | Sesiones, CSRF, permisos por objeto, estados, verificadores y concurrencia | Se observaron rechazos 403, 404 y 405 según el caso. Un solo pago aprobado ante solicitudes simultáneas. [Pruebas Django](evidencia/django.txt) |
| 3.1.4 Instalación | Entorno aislado, versiones fijadas, migración desde cero, semilla dos veces, arranque | `pip check` correcto, sin cambios de modelos pendientes, mismos conteos en ambas semillas. [Instalación](evidencia/instalacion.txt) · [Servidor](evidencia/servidor.txt) |
| 3.1.5 Ejecución de pruebas | Pruebas de reglas, HTTP y dos conexiones SQLite, recorrido con cuatro sesiones | 32 casos aprobados, más dos recorridos reales del navegador. [Suite de cuentas](../care/tests/test_accounts.py) · [Suite de reservas](../care/tests/test_bookings.py) · [Playwright](recorrido.py) |
| 3.1.6 Comparación | Se contrasta cada resultado esperado y observado y se delimitan los pendientes | Matrices siguientes, correcciones reproducidas y repetición final aprobada |

## Entorno y reproducción

Linux, Python 3.12.14, Django 5.2.20, SQLite 3.53.1, Pillow 13.0.0, Playwright 1.62.0 y Chromium 156.0.8078.79 sin interfaz gráfica. Zona `America/Santiago`, persistencia de fechas en UTC. Se emplearon las versiones de [requirements.txt](../requirements.txt) y el navegador disponible en `/usr/bin/chromium`. El entorno opcional con [requirements-browser.txt](../requirements-browser.txt) también se instaló desde cero y pasó `pip check` y `manage.py check`.

El [README](../README.md) incluye los comandos de PowerShell y la preparación de una base separada. Desde la raíz, con el entorno creado, estos son los comandos de verificación y el recorrido ejecutado en Linux. Para el último comando debe estar activo el servidor de prueba con `ALOKID_DEMO=1`, comisión 15 y los turnos libres. Se usó 3051 en la pasada final, equivalente a 3050 en las instrucciones de repetición.

```bash
.venv/bin/python manage.py check
.venv/bin/python manage.py makemigrations --check --dry-run
.venv/bin/python manage.py test -v 2
python docs/recorrido.py --base http://127.0.0.1:3051 --output evidencia-local
```

## Matriz de pruebas automatizadas

Los identificadores de evidencia son los métodos exactos de la suite. El [registro completo](evidencia/django.txt) permite consultar cada uno con su descripción y su resultado `ok`. Las pruebas de acceso aceleran el hash de contraseñas únicamente en su clase de prueba. Las cuentas creadas por la aplicación y la semilla usan los verificadores normales de Django.

### Cuentas, perfiles, agenda y búsqueda

| Historia y caso | Resultado esperado | Resultado observado | Evidencia |
|---|---|---|---|
| A01 · Repetir la semilla tras decidir una ficha | Sin duplicados ni pérdida de decisión | 7 usuarios y perfiles, 28 horarios, 3 reservas, 3 pagos y 3 reseñas. Se mantuvo el rechazo | `test_seed_twice` |
| A02 · Registrar familia, salir y volver | Sin escalamiento de rol ni redirección externa | Cuenta familiar sin privilegios, cierre correcto y retorno a búsqueda tras autenticación | `test_registration_login_logout` |
| A03 · Registro inválido | Bloquear administración pública, usuario duplicado, ficha incompleta y clave débil | Los cuatro envíos mostraron errores sin crear usuarios | `test_registration_errors` |
| A04 · Revisar cuidadora nueva | Aprobación exclusiva de administración y datos internos privados | No visible antes de aprobar, nota vacía rechazada, decisión con autor y fecha, aviso y perfil público sin ficha interna | `test_register_carer_review` |
| A05 · Intentar contratar pendiente o rechazada | No aparece y el acceso directo no crea reserva | Ambos estados excluidos y POST directo 404 | `test_rejection_and_direct_booking` |
| A06 · Administrar horarios | Solo titular, sin cruce ni eliminación si hay solicitudes | Alta válida, familia 403, cuidadora ajena 404, cruce bloqueado y eliminación posible tras cancelación | `test_availability_ownership_and_bookings` |
| A07 · Filtrar por comuna y horario | Solo perfiles aptos con el intervalo completo libre | Dos perfiles en Iquique, uno en Alto Hospicio. Fechas inválidas o pasadas sin resultados. Se descontó el turno pagado y se conservó el contiguo | `test_directory_filters` |
| A08 · Avisos y panel por rol | Separar avisos y proteger panel | La familia marcó solo sus avisos. El panel respondió 403 | `test_notices_scoped` |
| A09 · Desactivar demo | Ocultar accesos rápidos | La página de ingreso omitió los controles de cuentas ficticias | `test_login_without_demo` |
| A10 · Destino relativo y usuario sin perfil | Evitar errores internos | Registro con destino inválido vuelve al inicio. La cuenta sin perfil ve un error controlado | `test_relative_next_and_orphan_account` |

### Reservas, autorizaciones y seguimiento

| Historia y caso | Resultado esperado | Resultado observado | Evidencia |
|---|---|---|---|
| R01 · Recorrido HTTP completo | Tres sesiones separadas, CSRF y cierre usando solo PIN | Desde búsqueda hasta 5/5, reporte al minuto 45 y alerta atendida. Sesiones iniciadas con `force_login` | `test_http_demo_journey` |
| R02 · Solicitar turno inválido | Exigir cuidadora verificada, cobertura, orden y fecha futura | Ninguna reserva creada en los casos inválidos | `test_request_requires_eligible_carer_and_time` |
| R03 · Responder y cancelar | Solo la asignada decide, estados terminales sin cobro | No se pudo pagar antes de aceptar, revivir el rechazo ni pagar tras cancelar | `test_decision_and_cancellation` |
| R04 · Rechazo, reintento e histórico | Conservar aceptación e importes originales | Rechazo y luego un aprobado por $12.000, comisión $1.800 y neto $10.200. Al cambiar tarifa y porcentaje solo la solicitud nueva pasó a $16.000 y $3.200 | `test_decline_retry_and_snapshot` |
| R05 · Cruce mínimo y consecutivo | Impedir un minuto de cruce, permitir el extremo común | El turno de 11:59 quedó sin cobro, el de 12:00 se confirmó | `test_conflicting_and_adjacent_payments` |
| R06 · Pagar después de retirar disponibilidad | Comprobar nuevamente el intervalo | Sin cobertura no hubo cargo aprobado y siguió aceptada | `test_availability_rechecked_at_payment` |
| R07 · Cancelar después del pago | Reembolsar, invalidar inicio y liberar la franja | Un reembolso por $12.000 con fecha. Falló el PIN anterior y otra reserva pudo ocupar el turno | `test_refund_releases_time` |
| R08 · PIN incorrecto, bloqueado o vencido | Cinco intentos compartidos y vencimiento efectivo | Cinco fallos persistidos, luego QR bloqueado. Se forzó expiración en BD y el PIN nuevo no se consumió. Estado confirmado intacto | `test_wrong_expired_and_limited_pin` |
| R09 · Usar QR y PIN en etapas distintas | Uso único compartido y código de cierre diferente | QR de inicio consumido, PIN anterior y método alternativo rechazados. Cierre con PIN distinto y horas registradas | `test_qr_and_pin_share_single_use` |
| R10 · Reemitir o intercambiar QR | Rechazar el anterior y el de otra reserva | Ambas reservas permanecieron confirmadas | `test_qr_is_bound_to_booking_and_replaces_previous` |
| R11 · Inicio anticipado o doble | Respetar horario sin demo y una sola activa por cuidadora | Inicio anticipado bloqueado fuera de demo. No se abrió un segundo servicio mientras el primero seguía activo | `test_start_requires_open_window_and_free_carer` |
| R12 · Acciones de terceros | Restringir pago, cancelación, emisión y validación | Se denegaron operaciones ajenas y no se consumieron intentos | `test_actor_permissions` |
| R13 · Reportar por bloque | Un envío al cumplir cada múltiplo de 45 minutos | Antes del primer bloque, duplicado y bloque adelantado rechazados. Reportes aceptados a 45 y 90 minutos con aviso | `test_reports_follow_elapsed_blocks` |
| R14 · Desactivar el reloj demo | Control ausente y POST bloqueado | Sin botón ni adelanto, respuesta 403 y cero minutos añadidos | `test_demo_off` |
| R15 · Adjuntar una imagen privada | Validar formato y tamaño, restringir lectura | Se rechazaron datos falsos y tamaño excesivo. PNG 16 × 16 recuperado por participantes, administración y segunda familia recibieron 404. Reserva ajena también 404 | `test_private_image_and_booking` |
| R16 · Alerta y atención | Solo participantes en confirmada o activa. Solo administración atiende | Alerta familiar en confirmada y de cuidadora en activa. Se persistieron autor, atención, fecha, nota y avisos | `test_alerts_and_attention` |
| R17 · Valorar el servicio | Familia titular, servicio finalizado, una vez, rango 1 a 5 | Se rechazaron envío prematuro, tercero, 0, 6 y duplicado. Se conservó la reseña de 5 | `test_one_review_per_finished_service` |
| R18 · Método HTTP, CSRF y precio manipulado | Solo POST válido y monto del servidor | GET 405, sin token 403, envío válido con total adulterado mantuvo $12.000 | `test_http_actions_and_csrf` |
| R19 · Consultar de nuevo un código | No revelar PIN o QR en sesión o recarga del detalle | PIN de seis dígitos y PNG válido solo en emisión con `no-store`. GET posterior sin ambos y sesión sin PIN | `test_http_authorization_is_not_cached` |
| R20 · Forzar duplicados por ORM | Rechazo independiente de la interfaz | SQLite produjo `IntegrityError` en cobro aprobado, bloque y valoración duplicados | `test_database_rejects_duplicates` |
| R21 · Dos pagos simultáneos con cruce | Un único ganador | Dos conexiones sincronizadas. Una aprobación y un rechazo por conflicto | `test_concurrent_overlapping` |
| R22 · Dos pagos simultáneos de la misma reserva | Misma confirmación y comprobante | Ambas conexiones obtuvieron el mismo ID y se creó un único pago | `test_concurrent_duplicate` |

R21 y R22 usan `TransactionTestCase`, archivo SQLite real, dos hilos, dos conexiones y una barrera antes de confirmar. También se repitió el par diez veces durante el desarrollo, con 20 ejecuciones correctas. Esto verifica esas dos carreras locales. No es una prueba de carga distribuida.

## Matriz del recorrido en Chromium

Los archivos [390/resultados.json](evidencia/390/resultados.json) y [1280/resultados.json](evidencia/1280/resultados.json) registran el resultado individual de cada control junto con su captura. Las carpetas contienen las 46 imágenes completas. Los números siguientes corresponden al prefijo de cada archivo en ambos anchos.

| Historia y capturas | Esperado | Observado en el recorrido final | Muestra |
|---|---|---|---|
| 01–04 · Portada, registro, ingreso y agenda | Acceso por teclado y roles separados | Primer Tab al salto de contenido, apertura y cierre del menú móvil con retorno del foco, dos roles de registro, cuatro sesiones con contraseña real de prueba y agenda visible | [Registro](evidencia/390/02-registro.png) · [Ingreso](evidencia/1280/03-ingresar.png) |
| 05–08 · Buscar y solicitar | Conservar fecha y horario al abrir el perfil y crear la reserva | Camila disponible, reserva 4 para 10:00–12:00 y reserva 5 para 12:00–14:00. Ambas aparecieron en la cuenta de la cuidadora | [Perfil](evidencia/1280/06-perfil.png) · [Solicitud](evidencia/390/07-solicitud.png) |
| 09–12 · Aceptar, rechazar pago, reintentar y duplicar | Rechazar POST sin token y evitar cobro doble | 403 sin CSRF, luego aceptación, rechazo, aprobación y el mismo comprobante desde otra pestaña. El turno ocupado desapareció para familia2 | [Rechazo](evidencia/390/10-rechazo.png) · [Comprobante](evidencia/1280/11-comprobante.png) |
| 13–16 · Iniciar, avanzar, enviar y leer reporte | Respetar etapa, bloque y permisos | Inicio por PIN a 1280 y QR a 390. Antes de 45 minutos no hubo formulario, al adelantar se habilitó una vez. Aviso, texto y archivo 200 para la familia, archivo y reserva 404 para la segunda | [Reporte](evidencia/390/16-reporte.png) |
| 17–19 · Atender alerta | Persistir, mostrar al panel y devolver respuesta | A 1280 la activó la familia, a 390 la cuidadora. Administración registró una nota visible para quien la levantó | [Panel](evidencia/390/18-panel.png) · [Respuesta](evidencia/1280/19-atencion.png) |
| 20–23 · Cerrar y calificar | Código distinto, resumen, reseña única, salida segura | Cierre con QR a 1280 y PIN a 390. Se rechazó un PIN incorrecto en cada recorrido. Reseña visible, duplicado rechazado desde otra pestaña y reserva protegida al salir | [Resumen](evidencia/390/20-cierre.png) · [Reputación](evidencia/1280/22-reputacion.png) |

Cada prueba de QR descargó el PNG generado y lo seleccionó en la sesión de la cuidadora. jsQR lo decodificó en Chromium. Las capturas omiten la emisión y no conservan PIN o QR utilizables. El adjunto es una captura de la ilustración ficticia de la portada.

## Comparación, correcciones y límites comprobados

- **Accesibilidad.** Se hizo un barrido adicional con axe-core 4.14.1 en ocho rutas por ancho. Las 16 listas de infracciones detectadas quedaron vacías en el [registro](evidencia/accesibilidad.txt). También se revisaron foco, etiquetas y capturas. Esto no acredita conformidad WCAG completa ni sustituye una prueba con lector de pantalla.
- **Desarrollo y repetición.** Durante la integración se detectaron rutas aún sin conectar y una cabecera móvil comprimida. Se completaron las rutas y se añadió el menú adaptable. La edición nativa de Chromium usaba orden estadounidense. Se corrigió la presentación en reposo a día-mes-año y 24 horas. Dos errores 500 al ingresar sin perfil o usar una redirección relativa inválida se corrigieron y quedaron cubiertos por A10. El recorrido final se volvió a ejecutar desde cero.
- **Controles complementarios.** En el desarrollo se revisaron 67 respuestas de listado, detalle y emisión, 28 lecturas para cuatro identidades en siete combinaciones de estado y modo, y 79 páginas de reservas ya renderizadas por cada ancho. Los controles esperados se mostraron solo al rol correspondiente y no se detectaron desbordes tras ajustar la cabecera. Son comprobaciones adicionales de desarrollo, separadas de la suite y de las 46 capturas reproducibles.
- **Base y archivos.** Tras los dos turnos de navegador se observaron 5 reservas finalizadas incluidas las 3 históricas, 7 intentos de pago, 4 autorizaciones consumidas, 2 reportes con archivo, 2 alertas atendidas, 5 valoraciones y 20 avisos. `integrity_check` devolvió `ok` y `foreign_key_check` devolvió una lista vacía. Los bytes están en archivos privados del equipo y la referencia en SQLite. Ningún directorio de adjuntos se expone como estático.
- **Instalación y red.** La instancia de presentación en 3000 respondió HTTP 200 en inicio, ingreso y búsqueda con hosts admitidos y 400 con un host ajeno. Se comprobaron las [distribuciones para CPython 3.12 y Windows x64](evidencia/paquetes-windows.txt) mediante descarga de paquetes desde Linux. La ejecución de PowerShell en Windows, un celular real en la misma Wi-Fi, la captura física con cámara, Safari y Firefox **quedan pendientes**.
- **Alcance de la Unidad 2.** Quedan pendientes Django REST Framework, Supabase Auth, PostgreSQL, Supabase Storage, despliegue en nube y cualquier base no relacional. No se verificaron bloqueos en PostgreSQL, políticas de almacenamiento remoto ni sincronización con terceros. Los pagos, reembolsos, antecedentes y alertas son exclusivamente simulados.
