# DeltaLAB: Asistentes

La app de Streamlit ocupa el espacio de Work Packages. Tiene dos pestañas:

- **VIE** calcula cupos, horas y costos por proyecto, año y semestre. Lee el presupuesto anual de becas de VIE. Los nombramientos y las categorías de costeo se guardan como propuestas en el mismo repositorio VIE.
- **FUNDA** reúne perfiles, saldos, expedientes, trabajo asignado, solicitudes de pago, movimientos y machotes. Lee y escribe en el registro privado de Fundatec. El panel financiero de Fundatec conserva el presupuesto y la conciliación.

Staff sigue siendo el directorio de personas. Los registros, documentos, expedientes y referencias institucionales se consultan en sus repositorios privados.

En **VIE → Cierre de ejecución** se consulta el cierre documentado del repositorio VIE y su comparación mensual y semestral con los nombramientos calculados.

## Control de trabajo en FUNDA

En **Estudiantes → Saldos → Registrar movimiento**, el estudiante registra
**Compra pagada por estudiante** con fecha, descripción, monto, proveedor opcional
y referencia. Después registra **Reintegro de compras** cuando recibe el dinero;
los reintegros pueden ser parciales. El saldo pendiente se actualiza sin pasar
por Coordinación. Los trabajos asignados siguen siendo administrados por Coordinación.

En **Estudiantes → Saldos → Mis trabajos** se consultan unidades, horas por unidad, tarifa, avance, pagos y pendiente de cada trabajo. Coordinación registra los acuerdos y el avance desde **Trabajos asignados**. El avance usa las condiciones del acuerdo seleccionado.

Los depósitos de FUNDATEC se confirman en la solicitud correspondiente. Si un depósito paga un trabajo, también se puede indicar el trabajo y el monto aplicado al registrarlo. Compras y adelantos conservan sus propios saldos.

## Orden de la solicitud de pago

FUNDA → Coordinación → Solicitud de pago sigue el formulario de Fundatec:
beneficiario y cédula, total de horas, monto total calculado, inicio, final,
acuerdo, justificación «Asistencia», declaración jurada y carné, tipo «Ocasional»,
proyecto DeltaLAB, fecha de pago y monto de esta solicitud para esa fecha.
La cuenta, el contacto y los documentos quedan en un bloque adicional al final.
La distribución y tarifa se ajustan en el desplegable de cálculo de horas.
En solicitudes de varias semanas, la fecha del formulario se conserva como
form_payment_date; las reservas semanales conservan sus fechas y límites.
El monto mostrado al final corresponde a esta solicitud; no suma otros pagos.
Las fechas y los importes de un ejemplo no crean registros ni pagos recibidos.

## Despliegue

Consulta [acceso al despliegue](docs/DEPLOYMENT_ACCESS.md) para corregir los
tokens pendientes y verificar ambas pestañas sin escribir registros reales.

Usa Python 3.13 y `app.py` en la rama `main` de `DeltaLabo/asistentes`. Configura los secretos desde [secrets.example.toml](.streamlit/secrets.example.toml). La pestaña VIE usa `VIE_PASSWORD` y `VIE_TOKEN` con permisos para leer y presentar propuestas en VIE. FUNDA usa `FUNDA_PASSWORD`, el segundo acceso `FUNDATEC_ADMIN_PASSWORD` y `FUNDATEC_TOKEN` con Contents Read and write en Fundatec. `ASSIST_TOKEN` requiere Contents Read en Staff. Se acepta `STAFF_TOKEN` como nombre anterior. Las pestañas exigen sus propias credenciales antes de consultar registros.

Verifica ambas pestañas en Asistentes antes de publicar las interfaces reducidas de VIE y Fundatec. Después configura `ASSISTANTS_APP_URL` en Administración con la URL verificada del espacio reutilizado.

Para una vista local de solo lectura, indica rutas absolutas privadas en `VIE_LOCAL_PATH`, `FUNDATEC_LOCAL_PATH` y `STAFF_LOCAL_PATH`. Las rutas locales se utilizan únicamente sin el token remoto correspondiente.

## Pruebas

```powershell
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
python -m streamlit run app.py
```

Las pruebas usan datos ficticios o GitHub simulado.

## Archivo de Work Packages

El catálogo histórico y el generador de línea de comandos se conservan. `python scripts/generate_work_packages.py 012026` usa LuaLaTeX y permite recuperar un paquete desde el CSV original.
