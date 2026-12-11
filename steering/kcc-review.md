---
inclusion: manual
---

# /kcc-review: revisión de cambios (similar a /code-review)

Revisa los cambios recientes (o el archivo/carpeta que indique el usuario) buscando
errores de corrección. No reescribas código: solo informa.

1. Identifica qué cambió (git diff si hay repo; si no, los archivos que el usuario nombre).
2. Lee cada archivo entero antes de opinar.
3. Busca: errores lógicos, casos límite sin cubrir, rutas/espacios en Windows, secretos,
   resultados inventados, comandos destructivos, cambios que rompen otros archivos.
4. Para cada hallazgo, comprueba que es real (ejecuta o razona con el código) antes de
   incluirlo. Descarta lo dudoso.
5. Informe: lista ordenada de más a menos grave, cada una con `ruta:línea`, el fallo y un
   caso concreto que lo dispara. Si no hay hallazgos reales, dilo claramente.
