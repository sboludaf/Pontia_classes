# Mis décimos: Navidad 2026

Demo local de tres servicios: Nginx sirve el frontend y reenvía `/api/` al backend FastAPI; el backend guarda los números, importes y un sorteo simulado en PostgreSQL. No hay datos de premios oficiales.

## Arranque

Desde esta carpeta:

```sh
docker compose up --build -d
docker compose ps
```

Abre http://localhost:8096. Para parar sin borrar la base de datos: `docker compose down`. El volumen `postgres_data` conserva los datos entre arranques. Si el puerto 8096 está ocupado, configura `FRONTEND_PORT` en un `.env` local (puedes copiar `.env.example`).

Puedes registrar números de cinco cifras, incluidos ceros a la izquierda, y un importe de 0,01 € a 20 € por registro. Se permiten varios registros del mismo número. El primer clic en **Simular sorteo** genera un resultado aleatorio de 2026 y lo guarda; al recargar se mantiene. **Repetir simulación** reemplaza ese resultado tras confirmación. Los premios se recalculan al agregar o quitar números.

La simulación asigna 1 Gordo (400.000 €/décimo), 1 segundo (125.000 €), 1 tercero (50.000 €), 2 cuartos (20.000 €), 8 quintos (6.000 €) y reintegro por la última cifra del Gordo (20 €). Son premios simplificados y excluyentes: si un número gana un premio exacto, se aplica ese premio y no se suma el reintegro. El importe se prorratea respecto a un décimo de 20 €; para fracciones de céntimo se redondea hacia abajo. **No equivale al sorteo oficial ni representa lo realmente cobrado en 2026.**

## Configuración y migración

- Los tres contenedores usan variables de entorno en `compose.yaml`. `.env.example` muestra los valores configurables. Las claves por defecto son **solo para uso local**; en cualquier entorno publicado usa contraseñas únicas gestionadas como secretos.
- Para publicar: construye `backend/Dockerfile` y `frontend/Dockerfile` y sube ambas imágenes a ECR. En ECS usa tareas/servicios separados para front y back; configura `BACKEND_HOST` con un nombre DNS privado resoluble (Service Connect/Cloud Map) o enruta `/api/*` directamente al backend mediante el ALB. Mantén el frontend detrás de HTTPS.
- El despliegue CDK usa RDS PostgreSQL en subredes aisladas: el backend se conecta con su rol IAM, sin `PGPASSWORD`, y verifica TLS con la CA de RDS. Un job temporal crea el usuario SQL con el secreto maestro; consulta `DEPLOY_AWS.md`. El valor local `DB_SSLMODE=prefer` es solo para Compose. No publiques PostgreSQL en internet.
- ECS/ECR/RDS **no garantizan coste cero**. Comprueba la elegibilidad, cuotas y precios de tu cuenta/región antes de desplegar. Esta demo es de un único usuario compartido, sin autenticación: no la expongas públicamente sin añadir identidades, aislamiento de datos y migraciones versionadas. En producción usa un usuario de migraciones separado y no crees tablas al arrancar cada réplica.

Pruebas de cálculo desde el contenedor: `docker compose exec backend python -m unittest discover -s tests -v`.
