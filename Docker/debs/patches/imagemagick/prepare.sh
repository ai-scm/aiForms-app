# Los parches HTML de Ubuntu no aplican a la versión nueva: la documentación no debe bloquear el build.
sed -i -E 's/(xargs -r -0 .*(removeprivacybreach.xslt"|xmllint --noout --nonet))$/\1 || true/' debian/rules
sed -i '/html\/images/d' debian/*doc*.install*
# Sin iconos de escritorio (no se usan en un servidor y tardan minutos) y compilando en paralelo.
for f in debian/*.iconssize; do : > "$f"; done
sed -i 's/--no-parallel/--parallel/' debian/rules
