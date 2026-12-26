@echo off
csc /target:winexe /deterministic /win32icon:AlexClash.ico /out:AlexClash.exe AlexClash.cs Motor.cs Vivo.cs Decision.cs Estrategia.cs Torres.cs PanelTorres.cs Red.cs Pesos.cs Vision.cs Automatico.cs Rendimiento.cs Resultados.cs LecturaRival.cs Politica.cs /resource:vision.bin,vision.bin
