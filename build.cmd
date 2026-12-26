@echo off
csc /target:winexe /deterministic /win32icon:AlexClash.ico /out:AlexClash.exe AlexClash.cs Dashboard.cs Online.cs Extras.cs /r:System.Web.Extensions.dll Motor.cs Vivo.cs Decision.cs Estrategia.cs Torres.cs PanelTorres.cs Red.cs Pesos.cs Vision.cs Automatico.cs Rendimiento.cs Resultados.cs LecturaRival.cs Politica.cs /resource:Marca.png,Marca.png /resource:vision.bin,vision.bin
