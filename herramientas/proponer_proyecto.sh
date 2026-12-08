#!/usr/bin/env bash
# Deja en una rama el proyecto que acaba de recibir recibir_proyecto.py, listo para un pull request. Lo corre el workflow
# «Proyecto». No junta nada: el pull request lo mira y lo aprueba una persona.
#
#   ID=<id> AUTOR=<cuenta> NUMERO=<n del aviso> ORIGEN=<repo con permiso de escritura> bash herramientas/proponer_proyecto.sh
#
# Antes de guardar revisa el catálogo entero (herramientas/revisar.py). Deja el texto del pull request en $SALIDA/cuerpo-pr.md.
set -euo pipefail

: "${ID:?}" "${AUTOR:?}" "${NUMERO:?}" "${ORIGEN:?}"
SALIDA="${SALIDA:-${RUNNER_TEMP:-.}}"
[[ "$NUMERO" =~ ^[0-9]{1,9}$ ]] || { echo "El número del aviso no es un número." >&2; exit 1; }
[[ "$ID" =~ ^[a-z0-9]+(-[a-z0-9]+)*$ && ${#ID} -le 60 ]] || { echo "El id del proyecto no es válido." >&2; exit 1; }
[[ "$AUTOR" =~ ^[A-Za-z0-9]([A-Za-z0-9-]{0,37}[A-Za-z0-9])?$ ]] || { echo "La cuenta no es válida." >&2; exit 1; }
RAMA="proyecto-$NUMERO"

python3 herramientas/revisar.py .
git checkout -q -B "$RAMA"
git add -- proyectos fotos galeria
if git diff --cached --quiet; then
  echo "No hay nada nuevo que proponer." >&2
  exit 1
fi
git -c user.name="talla-catalogo" -c user.email="talla-catalogo@users.noreply.github.com" \
  commit -q -m "Proyecto: $ID (#$NUMERO)"
git push -q "$ORIGEN" "HEAD:refs/heads/$RAMA"

cat > "$SALIDA/cuerpo-pr.md" <<TEXTO
Proyecto \`$ID\`, publicado por @$AUTOR desde Talla.

La revisión automática ya pasó: el paquete traía solo la receta y dos fotos, la receta pasa el formato de Talla, y las fotos
van sin la ubicación ni los datos de la cámara. Los planos (\`galeria/$ID/planos/\`) no venían en el paquete: los dibujó
este catálogo desde la receta.

Antes de juntarlo, una persona mira:

- [ ] La foto (\`galeria/$ID/foto.jpg\`) es del proyecto y no muestra nada privado ni ajeno.
- [ ] El nombre, la descripción y los pasos se entienden y no traen nada raro.
- [ ] En Talla el proyecto se abre y no le falta nada para cortarse.

Closes #$NUMERO
TEXTO
echo "Quedó en la rama $RAMA."
