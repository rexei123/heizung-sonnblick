"""Eine Datei je Regel (Spezifikation C, 05.12.2026).

Die Registry steht in ``auffaelligkeiten.registry`` und nicht hier: ein
Paket-``__init__``, der zwanzig Module importiert, laedt sie bei jedem
Zugriff auf irgendeine Regel — und beim Hinzufuegen einer Wetter-Regel
waere nicht zu sehen, dass sie dazugehoert.
"""
