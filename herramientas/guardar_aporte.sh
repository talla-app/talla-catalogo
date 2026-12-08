#!/usr/bin/env bash
# Suma un aporte al aprendizaje y lo guarda en la rama principal. Lo corre el workflow «Aprendizaje» por cada formulario.
#
#   CUERPO="<el texto del formulario>" ORIGEN="<el repo, con permiso de escritura>" NUMERO=<el número del issue> \
#     bash herramientas/guardar_aporte.sh
#
# Dos formularios pueden llegar al mismo tiempo. Por eso en cada intento parte de lo último que hay en la rama principal,
# suma, y sube; si otro subió primero, parte de nuevo. Así no se pierde un aporte ni se pisa el de otro.
# Escribe sumo=si o sumo=no en $GITHUB_OUTPUT. Sale con 1 si no pudo guardar.
# El texto del formulario llega por la variable CUERPO y lo lee Python como datos: aquí no se usa en ningún comando.
set -euo pipefail

RAMA="${RAMA:-main}"
: "${ORIGEN:?falta ORIGEN}"
if ! [[ "${NUMERO:-}" =~ ^[0-9]{1,9}$ ]]; then echo "NUMERO no es un número" >&2; exit 1; fi

salida() { if [ -n "${GITHUB_OUTPUT:-}" ]; then echo "sumo=$1" >> "$GITHUB_OUTPUT"; fi; echo "sumo=$1"; }

for intento in 1 2 3 4 5; do
  git fetch --quiet "$ORIGEN" "$RAMA"
  git reset --quiet --hard FETCH_HEAD
  python3 herramientas/sumar_aporte.py .
  if git diff --quiet -- aprendizaje; then salida no; exit 0; fi
  python3 herramientas/revisar.py . > /dev/null || { echo "el catálogo no queda entero con este aporte" >&2; exit 1; }
  git add aprendizaje/reglas.json aprendizaje/index.json
  git -c user.name="talla-catalogo" -c user.email="talla-catalogo@users.noreply.github.com" \
    commit --quiet -m "Aprendizaje: aporte #${NUMERO}"
  if git push --quiet "$ORIGEN" "HEAD:${RAMA}"; then salida si; exit 0; fi
  sleep "$((intento * 2))"
done
echo "no pude guardar el aporte después de 5 intentos" >&2
exit 1
