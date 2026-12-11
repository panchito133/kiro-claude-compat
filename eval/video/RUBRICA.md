# Rúbrica visual para vídeos de video-poc (Kiro vs Claude)

Se puntúa sobre la hoja de contacto del vídeo mudo (etapa 1), antes de gastar voz.
Cada criterio: 0 = falla, 1 = flojo, 2 = bien. Total 0-16. Los puntúa Claude mirando la hoja y el usuario
confirma o corrige (el gusto final es del usuario).

| # | Criterio | Qué se mira |
|---|---|---|
| 1 | Gancho | Fotograma 0-1 s: imagen grande y texto claro, sin vacío |
| 2 | Ocupación | La mitad inferior de cada escena tiene contenido; sin zonas muertas grandes |
| 3 | Jerarquía | Un protagonista por escena (≥ 40 % del alto); el texto no compite con él |
| 4 | Limpieza | Nada se solapa sin querer (objeto sobre personaje, texto sobre texto) |
| 5 | Ritmo visual | Alterna oscuro/claro y encuadres; no hay 2 escenas seguidas casi idénticas |
| 6 | Movimiento | Hay animación con intención (entrada, énfasis), no solo texto que aparece |
| 7 | Coherencia | Una paleta y un estilo en todo el vídeo; créditos/rótulos legibles y con sentido |
| 8 | Fidelidad | Cada escena ilustra lo que dice su frase; sin elementos sueltos sin función |

## Referencia: PsychoMantis (Kiro, 27-nov, 58 s) — puntuación de Claude sobre la hoja de contacto

| # | Pts | Nota |
|---|---|---|
| 1 | 2 | Tarjeta + personaje + "Reads your saves" desde el inicio |
| 2 | 1 | "Other saves" y "The fix": mitad inferior casi vacía |
| 3 | 2 | Protagonista claro en la mayoría |
| 4 | 1 | Escena 4: la consola se mezcla con la cara de Mantis; escena "Put it down": dos rectángulos azules sin función |
| 5 | 2 | Alterna bien oscuro/claro |
| 6 | 1 | No se aprecia en estáticos; verificar en vídeo |
| 7 | 1 | Crédito "Illustration after a CC BY photo (NASA/Hubble)" no pega con un personaje encapuchado |
| 8 | 1 | Los rectángulos de "Put it down" no ilustran nada |
| **Total** | **11/16** | Sólido, no "blando": los fallos son limpieza y relleno, comprobables con una revisión |

## Protocolo del piloto (gasta créditos de Kiro: lo lanza el usuario)

1. Mismo encargo (nuevo, congelado) en dos chats de Kiro limpios: A con modelo **Auto**, B con **Opus 5.5**.
   Ambos paran en la etapa 1 (vídeo mudo). Sin voz, sin gasto de ElevenLabs.
2. Anotar créditos de cada chat (Kiro los muestra) y si hubo preguntas o fallos de herramientas.
3. Claude puntúa las dos hojas con esta rúbrica; el usuario confirma.
4. Segunda vuelta: Claude escribe correcciones concretas desde la hoja; Kiro las aplica; se vuelve a puntuar.
   Mide cuánto sube la nota con revisión.

Lectura: si B >> A, el problema es el modelo. Si A ≈ B y ambos bajan de ~11, es el encargo o las reglas.
Si la segunda vuelta sube 3+ puntos, el bucle de revisión de Claude compensa gran parte de la brecha.
