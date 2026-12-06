"""
Ember Launcher: свой лаунчер для Minecraft с собственным интерфейсом.
Иконки и фоны рисуются кодом, внешних картинок не нужно (свой фон можно выбрать в настройках).

Установка:  pip install minecraft-launcher-lib
            pip install pillow          (по желанию: свой фон в JPG/WebP)
Запуск:     python ember_launcher.py
Игра, Java и загрузчики скачиваются с официальных серверов Mojang, Fabric, Quilt, Forge, NeoForge.
Моды ищутся и ставятся с Modrinth.
Вход: офлайн (по нику) или аккаунт Ely.by (скины с сайта ely.by).
"""
import base64
import hashlib
import json
import math
import os
import platform
import queue
import tarfile
import zipfile
import random
import shutil
import struct
import subprocess
import sys
import re
import threading
import time
import tkinter as tk
import traceback
import uuid
import webbrowser
import zlib
from concurrent.futures import ThreadPoolExecutor
from itertools import accumulate
from pathlib import Path
from tkinter import filedialog, messagebox

import minecraft_launcher_lib as mll
import requests

try:  # Pillow нужен только для своего фона в JPG/WebP и красивого масштабирования
    from PIL import Image
except Exception:  # noqa
    Image = None

# ───────────────────────── настройки и пути ─────────────────────────
LAUNCHER_VERSION = "5.12.43"
ROOT = Path.home() / ".ember_launcher"
GAME_DIR = ROOT / "minecraft"
MODS_DIR = GAME_DIR / "mods"
RP_DIR = GAME_DIR / "resourcepacks"
CFG_FILE = ROOT / "config.json"
LOG_FILE = ROOT / "launcher.log"
AUTHLIB_JAR = ROOT / "authlib-injector.jar"

LOADERS = [("vanilla", "Vanilla"), ("fabric", "Fabric"), ("quilt", "Quilt"),
           ("forge", "Forge"), ("neoforge", "NeoForge"), ("optifine", "OptiFine")]
LOADER_NAMES = dict(LOADERS)
LOADER_HINTS = {
    "vanilla": "Чистая игра без модов.",
    "fabric": "Лёгкий загрузчик: Sodium, Iris, Lithium и другие моды на FPS.",
    "quilt": "Форк Fabric, запускает и моды Fabric.",
    "forge": "Классический загрузчик: большие сборки и старые моды (папка mods).",
    "neoforge": "Современная ветка Forge, версии 1.20.2 и новее.",
    "optifine": "Шейдеры и оптимизация. Ставится отдельно: кнопки ниже.",
}
# какой набор модов нужен загрузчику: у каждой группы своя папка mods
MODS_GROUP = {"vanilla": "none", "optifine": "none", "fabric": "fabric", "quilt": "fabric",
              "forge": "forge", "neoforge": "neoforge"}
MR_LOADERS = {"fabric": ["fabric"], "quilt": ["quilt", "fabric"], "forge": ["forge"], "neoforge": ["neoforge"]}
LEGACY_FABRIC_META = "https://meta.legacyfabric.net/v2/versions"   # Fabric для Minecraft старше 1.14
FABRIC_NATIVE_MIN = (1, 14)       # с этой версии игры Fabric поддерживает сам
FABRIC_OLD_MIN = (1, 0)           # старые релизы Fabric показываем начиная с 1.0.0
NEOFORGE_META = "https://maven.neoforged.net/api/maven/versions/releases/net/neoforged/neoforge"
DEFAULTS = {
    "nick": "Player", "version": "1.21.11", "fabric": True, "loader": "fabric", "mods_active": "fabric",
    "ram": 4, "jvm_args": "", "close_on_start": False, "show_all": False, "new_menu": False, "new_ui": False,
    "mode": "offline", "client_token": "", "ely": {},
    "opt_mods": {}, "opt_deps": [], "mr_mods": {}, "ely_skins": True, "welcome_sound": "ember", "lang": "ru",
    "theme": "default", "bg": "claws", "bg_custom": "", "bg_dim": 45,
    "accounts": [], "active": "",
    "java_mode": "auto", "java_custom": "", "jvm_preset": "none", "java_console": False,
    "guide_seen": False, "seen_version": "",
    "music_on": True, "music_vol": 50, "welcome_vol": 100,
}

ELY_AUTH = "https://authserver.ely.by/auth"
ELY_INJECTOR_API = "https://authserver.ely.by/api/authlib-injector"
AUTHLIB_LATEST = "https://authlib-injector.yushi.moe/artifact/latest.json"
AUTHLIB_GITHUB = "https://api.github.com/repos/yushijinhun/authlib-injector/releases/latest"

# ───────────────────────── темы и фоны ─────────────────────────
# col: цвета интерфейса; bgc/glow/core: цвета фона; pnl/pa: цвет и прозрачность панелей поверх фона;
# tmul/twhite: насколько затемнять/осветлять готовые фоны (океан, лес и т.д.) под тему.
# Внутри одной темы все цвета разные: так плавный переход тем работает без путаницы.
THEMES = {
    "default": {
        "name": "По умолчанию", "light": False, "tmul": 1.0, "twhite": 0.0,
        "col": {"bg": "#120e0e", "panel": "#0d0a0a", "card": "#1c1515", "field": "#140f0f",
                "line": "#3a2a2a", "hover": "#241a1a",
                "accent": "#a4161a", "accent_l": "#e04a4f", "accent_h": "#c1272d", "accent_d": "#6f0f12",
                "sel": "#6f0f12", "text": "#f2eaea", "muted": "#a39494", "off": "#4a3c3c"},
        "bgc": (18, 14, 14), "glow": (135, 14, 22), "core": (232, 46, 54), "pnl": (30, 22, 22), "pa": .64,
    },
    "dark": {
        "name": "Тёмный", "light": False, "tmul": .85, "twhite": 0.0,
        "col": {"bg": "#141414", "panel": "#0e0e0e", "card": "#1e1e1e", "field": "#161616",
                "line": "#363636", "hover": "#282828",
                "accent": "#a4161a", "accent_l": "#e04a4f", "accent_h": "#c1272d", "accent_d": "#6f0f12",
                "sel": "#5c1417", "text": "#eeeeee", "muted": "#9a9a9a", "off": "#444444"},
        "bgc": (20, 20, 20), "glow": (110, 18, 24), "core": (214, 52, 58), "pnl": (28, 28, 28), "pa": .66,
    },
    "superdark": {
        "name": "Супертёмный", "light": False, "tmul": .55, "twhite": 0.0,
        "col": {"bg": "#050505", "panel": "#000000", "card": "#0e0e0e", "field": "#080808",
                "line": "#242424", "hover": "#181818",
                "accent": "#a4161a", "accent_l": "#e04a4f", "accent_h": "#c1272d", "accent_d": "#6f0f12",
                "sel": "#4a1013", "text": "#f4f4f4", "muted": "#8a8a8a", "off": "#333333"},
        "bgc": (5, 5, 5), "glow": (90, 10, 16), "core": (200, 40, 48), "pnl": (0, 0, 0), "pa": .72,
    },
    "light": {
        "name": "Светлый", "light": True, "tmul": 1.0, "twhite": .78,
        "col": {"bg": "#f2eded", "panel": "#e6dfdf", "card": "#ffffff", "field": "#f8f4f4",
                "line": "#d6cbcb", "hover": "#efe7e7",
                "accent": "#c1272d", "accent_l": "#b3191f", "accent_h": "#d83a40", "accent_d": "#8f1216",
                "sel": "#f4d0d2", "text": "#241a1a", "muted": "#6f6262", "off": "#cbbebe"},
        "bgc": (242, 237, 237), "glow": (238, 190, 192), "core": (222, 92, 98), "pnl": (255, 255, 255), "pa": .72,
    },
    "newyear": {  # новогодняя: хвойный зелёный, красный акцент и падающий снег (snow)
        "name": "Новогодняя", "light": False, "tmul": .8, "twhite": 0.0, "snow": True,
        "col": {"bg": "#0b1a15", "panel": "#07120e", "card": "#12261e", "field": "#0d1e18",
                "line": "#2f5446", "hover": "#1b3a2d",
                "accent": "#c8202b", "accent_l": "#ff6a70", "accent_h": "#e0343f", "accent_d": "#8a1219",
                "sel": "#5a1a20", "text": "#f4faf6", "muted": "#9bbcae", "off": "#3f5f52"},
        "bgc": (11, 26, 21), "glow": (28, 120, 78), "core": (226, 70, 76), "pnl": (14, 34, 27), "pa": .66,
    },
}
BACKGROUNDS = [("claws", "Когти"), ("plain", "Однотонный"), ("ocean", "Океан"), ("forest", "Лес"),
               ("dusk", "Закат"), ("stars", "Звёзды"), ("grid", "Сетка"), ("custom", "Свой фон")]
GRADS = {"ocean": ((6, 24, 52), (16, 82, 128)), "forest": ((8, 34, 22), (30, 92, 56)),
         "dusk": ((30, 14, 56), (136, 46, 64))}

# Палитра интерфейса: словарь меняется на лету при смене темы
COL = dict(THEMES["default"]["col"])
FONT = "Segoe UI"

# ───────────────────────── языки интерфейса ─────────────────────────
# Тексты в коде написаны по-русски: это ключи. Перевод подставляется при выводе на экран и в окна,
# так что новые надписи достаточно добавить в таблицу ниже (русский, English, Українська, Español).
# (русский оригинал, English, Українська, Español)
_I18N_ROWS = [
("Чистая игра без модов.", "Plain game, no mods.", "Чиста гра без модів.", "Juego puro, sin mods."),
("Лёгкий загрузчик: Sodium, Iris, Lithium и другие моды на FPS.", "Lightweight loader: Sodium, Iris, Lithium and other FPS mods.", "Легкий завантажувач: Sodium, Iris, Lithium та інші моди на FPS.", "Cargador ligero: Sodium, Iris, Lithium y otros mods de FPS."),
("Форк Fabric, запускает и моды Fabric.", "A Fabric fork that also runs Fabric mods.", "Форк Fabric, запускає й моди Fabric.", "Un fork de Fabric que también ejecuta mods de Fabric."),
("Классический загрузчик: большие сборки и старые моды (папка mods).", "Classic loader: big modpacks and older mods (mods folder).", "Класичний завантажувач: великі збірки та старі моди (папка mods).", "Cargador clásico: grandes modpacks y mods antiguos (carpeta mods)."),
("Современная ветка Forge, версии 1.20.2 и новее.", "Modern branch of Forge, versions 1.20.2 and newer.", "Сучасна гілка Forge, версії 1.20.2 і новіші.", "Rama moderna de Forge, versiones 1.20.2 y posteriores."),
("Шейдеры и оптимизация. Ставится отдельно: кнопки ниже.", "Shaders and optimization. Installed separately: see the buttons below.", "Шейдери та оптимізація. Встановлюється окремо: кнопки нижче.", "Shaders y optimización. Se instala aparte: botones de abajo."),
("＋ Добавить аккаунт…", "＋ Add account…", "＋ Додати акаунт…", "＋ Añadir cuenta…"),
("По умолчанию", "Default", "За замовчуванням", "Predeterminado"),
("Тёмный", "Dark", "Темна", "Oscuro"),
("Супертёмный", "Super dark", "Надтемна", "Muy oscuro"),
("Светлый", "Light", "Світла", "Claro"),
("Когти", "Claws", "Пазурі", "Garras"),
("Однотонный", "Solid", "Однотонний", "Liso"),
("Океан", "Ocean", "Океан", "Océano"),
("Лес", "Forest", "Ліс", "Bosque"),
("Закат", "Sunset", "Захід", "Atardecer"),
("Звёзды", "Stars", "Зорі", "Estrellas"),
("Сетка", "Grid", "Сітка", "Cuadrícula"),
("Свой фон", "Custom", "Свій фон", "Fondo propio"),
("Скачиваю authlib-injector…", "Downloading authlib-injector…", "Завантажую authlib-injector…", "Descargando authlib-injector…"),
("Нужен большинству модов", "Required by most mods", "Потрібен більшості модів", "Lo necesitan la mayoría de mods"),
("Главный мод на FPS: новый движок отрисовки", "The main FPS mod: a new rendering engine", "Головний мод на FPS: новий рушій відмальовування", "El mod principal de FPS: nuevo motor de renderizado"),
("Оптимизация игровой логики", "Game logic optimization", "Оптимізація ігрової логіки", "Optimización de la lógica del juego"),
("Меньше оперативной памяти на игру", "Less RAM used by the game", "Менше оперативної пам'яті на гру", "Menos RAM para el juego"),
("Не рисует то, что скрыто за стенами", "Doesn't render what's hidden behind walls", "Не малює те, що сховано за стінами", "No dibuja lo que está oculto tras las paredes"),
("Быстрее интерфейс, текст и частицы", "Faster interface, text and particles", "Швидший інтерфейс, текст і частинки", "Interfaz, texto y partículas más rápidos"),
("Быстрый запуск и меньше памяти", "Faster startup and less memory", "Швидкий запуск і менше пам'яті", "Inicio rápido y menos memoria"),
("Быстрее сетевой стек", "Faster network stack", "Швидший мережевий стек", "Pila de red más rápida"),
("Многопоточная загрузка чанков", "Multithreaded chunk loading", "Багатопотокове завантаження чанків", "Carga de chunks multihilo"),
("Больше отсечения невидимых граней", "More culling of hidden faces", "Більше відсікання невидимих граней", "Más descarte de caras ocultas"),
("Снижает нагрузку, когда окно не в фокусе", "Reduces load when the window is out of focus", "Знижує навантаження, коли вікно не у фокусі", "Reduce la carga cuando la ventana no está en foco"),
("Быстрые сундуки, таблички и кровати", "Fast chests, signs and beds", "Швидкі скрині, таблички та ліжка", "Cofres, carteles y camas rápidos"),
("Дополнительные настройки для Sodium", "Extra settings for Sodium", "Додаткові налаштування для Sodium", "Ajustes adicionales para Sodium"),
("Шейдеры, совместимые с Sodium", "Shaders compatible with Sodium", "Шейдери, сумісні з Sodium", "Shaders compatibles con Sodium"),
("Совместимость Sodium с модами моделей", "Sodium compatibility with model mods", "Сумісність Sodium з модами моделей", "Compatibilidad de Sodium con mods de modelos"),
("Меньше отрисовки листвы", "Less foliage rendering", "Менше відмальовування листя", "Menos renderizado de follaje"),
("Быстрее генерация мира", "Faster world generation", "Швидша генерація світу", "Generación de mundo más rápida"),
("Оптимизация серверной части", "Server-side optimization", "Оптимізація серверної частини", "Optimización del lado del servidor"),
("Быстрый движок освещения", "Fast lighting engine", "Швидкий рушій освітлення", "Motor de iluminación rápido"),
("Мелкие оптимизации отрисовки", "Small rendering optimizations", "Дрібні оптимізації відмальовування", "Pequeñas optimizaciones de renderizado"),
("Чинит утечки памяти", "Fixes memory leaks", "Виправляє витоки пам'яті", "Arregla fugas de memoria"),
("Быстрое обновление списка серверов", "Fast server list refresh", "Швидке оновлення списку серверів", "Actualización rápida de la lista de servidores"),
("Быстрее загрузка мира", "Faster world loading", "Швидше завантаження світу", "Carga de mundo más rápida"),
("Меньше нагрузки при запуске", "Less load at startup", "Менше навантаження під час запуску", "Menos carga al iniciar"),
("Ускоряет отрисовку интерфейса", "Speeds up interface rendering", "Прискорює відмальовування інтерфейсу", "Acelera el renderizado de la interfaz"),
("Склеивает шарики опыта, меньше лагов", "Merges XP orbs, less lag", "Склеює кульки досвіду, менше лагів", "Une las orbes de experiencia, menos lag"),
("Быстрее запуск (старые версии)", "Faster startup (old versions)", "Швидший запуск (старі версії)", "Inicio más rápido (versiones antiguas)"),
("Быстрое освещение (старые версии)", "Fast lighting (old versions)", "Швидке освітлення (старі версії)", "Iluminación rápida (versiones antiguas)"),
("Популярные", "Popular", "Популярні", "Populares"),
("По релевантности", "By relevance", "За релевантністю", "Por relevancia"),
("Новые", "Newest", "Нові", "Nuevos"),
("Недавно обновлённые", "Recently updated", "Нещодавно оновлені", "Actualizados recientemente"),
("Релиз", "Release", "Реліз", "Estable"),
("Бета", "Beta", "Бета", "Beta"),
("Альфа", "Alpha", "Альфа", "Alfa"),
("Переключатель включает и выключает мод. Версию игры выбери справа.", "The switch turns a mod on or off. Choose the game version on the right.", "Перемикач вмикає і вимикає мод. Версію гри вибери праворуч.", "El interruptor activa o desactiva el mod. Elige la versión del juego a la derecha."),
("Вхожу…", "Signing in…", "Входжу…", "Iniciando sesión…"),
("Включена двухфакторная защита: введи пароль и код через двоеточие (пароль:123456)", "Two-factor protection is on: enter the password and code separated by a colon (password:123456)", "Увімкнено двофакторний захист: введи пароль і код через двокрапку (пароль:123456)", "Verificación en dos pasos activada: escribe la contraseña y el código separados por dos puntos (contraseña:123456)"),
("Не удалось найти authlib-injector", "Could not find authlib-injector", "Не вдалося знайти authlib-injector", "No se encontró authlib-injector"),
("authlib-injector скачался с ошибкой (контрольная сумма не совпала)", "authlib-injector downloaded with an error (checksum mismatch)", "authlib-injector завантажився з помилкою (контрольна сума не збіглася)", "authlib-injector se descargó con error (la suma de comprobación no coincide)"),
("Скачиваю патч Ely.by для скинов…", "Downloading the Ely.by skin patch…", "Завантажую патч Ely.by для скінів…", "Descargando el parche de Ely.by para skins…"),
("не удалось прочитать картинку", "could not read the image", "не вдалося прочитати картинку", "no se pudo leer la imagen"),
("для JPG и WebP нужен Pillow (pip install pillow), либо выбери PNG или GIF", "JPG and WebP need Pillow (pip install pillow), or pick PNG or GIF", "для JPG і WebP потрібен Pillow (pip install pillow), або вибери PNG чи GIF", "JPG y WebP requieren Pillow (pip install pillow), o elige PNG o GIF"),
("у этой версии мода нет файла", "this mod version has no file", "у цієї версії моду немає файлу", "esta versión del mod no tiene archivo"),
("Играть", "Play", "Грати", "Jugar"),
("Выбери загрузчик и версию", "Choose a loader and a version", "Обери завантажувач і версію", "Elige un cargador y una versión"),
("Аккаунт", "Account", "Акаунт", "Cuenta"),
("Версия", "Version", "Версія", "Versión"),
("— уже установлена", "— already installed", "— уже встановлена", "— ya instalada"),
("Новая", "Latest", "Нова", "Última"),
("Офлайн-аккаунт:\nскина нет", "Offline account:\nno skin", "Офлайн-акаунт:\nскіна немає", "Cuenta sin conexión:\nsin skin"),
("Моды", "Mods", "Моди", "Mods"),
("Добавить", "Add", "Додати", "Añadir"),
("Удалить", "Delete", "Видалити", "Eliminar"),
("Папка", "Folder", "Папка", "Carpeta"),
("Какая Java запускает игру", "Which Java runs the game", "Яка Java запускає гру", "Qué Java ejecuta el juego"),
("Флаги запуска (JVM)", "Launch flags (JVM)", "Прапори запуску (JVM)", "Flags de inicio (JVM)"),
("Авто (Java от Mojang)", "Auto (Java from Mojang)", "Авто (Java від Mojang)", "Auto (Java de Mojang)"),
("Adoptium Temurin · под версию игры", "Adoptium Temurin · matches the game version", "Adoptium Temurin · під версію гри", "Adoptium Temurin · según la versión del juego"),
("Java из системы", "System Java", "Java із системи", "Java del sistema"),
("Свой файл java…", "Custom java file…", "Власний файл java…", "Archivo java propio…"),
("Без дополнительных флагов", "No extra flags", "Без додаткових прапорів", "Sin flags adicionales"),
("Aikar · G1GC (меньше подвисаний)", "Aikar · G1GC (fewer stutters)", "Aikar · G1GC (менше підвисань)", "Aikar · G1GC (menos tirones)"),
("Мало памяти · SerialGC (слабые ПК)", "Low memory · SerialGC (weak PCs)", "Мало пам'яті · SerialGC (слабкі ПК)", "Poca memoria · SerialGC (PC débiles)"),
("Показывать консоль игры (java.exe)", "Show the game console (java.exe)", "Показувати консоль гри (java.exe)", "Mostrar la consola del juego (java.exe)"),
("Скачать Temurin", "Download Temurin", "Завантажити Temurin", "Descargar Temurin"),
("Java подбирается автоматически под версию игры (скачивается с серверов Mojang).", "Java is picked automatically for the game version (downloaded from Mojang).", "Java підбирається автоматично під версію гри (завантажується з серверів Mojang).", "Java se elige automáticamente según la versión del juego (se descarga de Mojang)."),
("Найдена Java в системе: ", "System Java found: ", "Знайдено Java в системі: ", "Java del sistema encontrada: "),
("Java в системе не найдена.", "No Java found in the system.", "Java в системі не знайдено.", "No se encontró Java en el sistema."),
("Выбран файл: ", "Selected file: ", "Обрано файл: ", "Archivo elegido: "),
("Файл Java не выбран.", "No Java file selected.", "Файл Java не обрано.", "No se ha elegido ningún archivo de Java."),
(": уже скачана.", ": already downloaded.", ": вже завантажено.", ": ya descargada."),
(": скачается при первом запуске (около 50 МБ).", ": will be downloaded on the first launch (about 50 MB).", ": завантажиться при першому запуску (близько 50 МБ).", ": se descargará en el primer inicio (unos 50 MB)."),
(": готово, Java скачана.", ": done, Java downloaded.", ": готово, Java завантажено.", ": listo, Java descargada."),
("Не удалось скачать Java: ", "Could not download Java: ", "Не вдалося завантажити Java: ", "No se pudo descargar Java: "),
("Скачиваю Java Temurin ", "Downloading Java Temurin ", "Завантажую Java Temurin ", "Descargando Java Temurin "),
("Распаковываю Java Temurin ", "Unpacking Java Temurin ", "Розпаковую Java Temurin ", "Descomprimiendo Java Temurin "),
("Выбери java.exe или javaw.exe", "Pick java.exe or javaw.exe", "Обери java.exe або javaw.exe", "Elige java.exe o javaw.exe"),
("Выбранный файл Java не найден. Выбери Java заново на вкладке «Код игры».", "The selected Java file was not found. Pick Java again on the “Game code” tab.", "Обраний файл Java не знайдено. Обери Java знову на вкладці «Код гри».", "No se encontró el archivo de Java elegido. Vuelve a elegirlo en la pestaña «Código del juego»."),
("Java в системе не найдена. Выбери другую Java на вкладке «Код игры».", "No Java found in the system. Pick another Java on the “Game code” tab.", "Java в системі не знайдено. Обери іншу Java на вкладці «Код гри».", "No se encontró Java en el sistema. Elige otra en la pestaña «Código del juego»."),
("Код игры", "Game code", "Код гри", "Código del juego"),
("На каком языке написан Minecraft", "What language Minecraft is written in", "Якою мовою написано Minecraft", "En qué lenguaje está escrito Minecraft"),
("Сейчас игра запускается на Java. Rust появится в будущих обновлениях.", "The game currently runs on Java. Rust will arrive in future updates.", "Зараз гра запускається на Java. Rust з'явиться в майбутніх оновленнях.", "Ahora el juego se ejecuta en Java. Rust llegará en futuras actualizaciones."),
("Будет добавлен в будущих обновлениях", "Will be added in future updates", "Буде додано в майбутніх оновленнях", "Se añadirá en futuras actualizaciones"),
("Выбери загрузчик справа вверху, чтобы искать моды", "Pick a loader at the top right to search for mods", "Обери завантажувач угорі праворуч, щоб шукати моди", "Elige un cargador arriba a la derecha para buscar mods"),
("Моды для ", "Mods for ", "Моди для ", "Mods para "),
(" · зелёная галочка: мод можно установить", " · green check: the mod can be installed", " · зелена галочка: мод можна встановити", " · marca verde: el mod se puede instalar"),
("Найти", "Search", "Знайти", "Buscar"),
("Только совместимые", "Compatible only", "Лише сумісні", "Solo compatibles"),
("Настройки", "Settings", "Налаштування", "Ajustes"),
("Доп. аргументы Java", "Extra Java arguments", "Дод. аргументи Java", "Argumentos extra de Java"),
("Закрывать лаунчер после запуска игры", "Close the launcher after the game starts", "Закривати лаунчер після запуску гри", "Cerrar el launcher al iniciar el juego"),
("Показывать снапшоты и старые версии (Alpha, Beta)", "Show snapshots and old versions (Alpha, Beta)", "Показувати снапшоти та старі версії (Alpha, Beta)", "Mostrar snapshots y versiones antiguas (Alpha, Beta)"),
("Скины Ely.by на серверах", "Ely.by skins on servers", "Скіни Ely.by на серверах", "Skins de Ely.by en servidores"),
("Папка игры", "Game folder", "Папка гри", "Carpeta del juego"),
("Тема", "Theme", "Тема", "Tema"),
("Фон", "Background", "Фон", "Fondo"),
("Выбрать файл…", "Choose file…", "Вибрати файл…", "Elegir archivo…"),
("Свой фон: PNG, GIF, JPG, WebP. Картинка подгоняется под окно без искажений.", "Custom background: PNG, GIF, JPG, WebP. The image is fitted to the window without distortion.", "Свій фон: PNG, GIF, JPG, WebP. Картинка підганяється під вікно без спотворень.", "Fondo propio: PNG, GIF, JPG, WebP. La imagen se ajusta a la ventana sin deformarse."),
("Свой фон: PNG или GIF. Для JPG и WebP поставь Pillow: pip install pillow", "Custom background: PNG or GIF. For JPG and WebP install Pillow: pip install pillow", "Свій фон: PNG або GIF. Для JPG і WebP встанови Pillow: pip install pillow", "Fondo propio: PNG o GIF. Para JPG y WebP instala Pillow: pip install pillow"),
("Оптимизация", "Optimization", "Оптимізація", "Optimización"),
("Обновить все", "Update all", "Оновити все", "Actualizar todo"),
("Для Vanilla и OptiFine моды не нужны. Выбери Fabric, Quilt, Forge или NeoForge в «Играть».", "Mods aren't needed for Vanilla and OptiFine. Choose Fabric, Quilt, Forge or NeoForge in “Play”.", "Для Vanilla та OptiFine моди не потрібні. Обери Fabric, Quilt, Forge або NeoForge в «Грати».", "Vanilla y OptiFine no necesitan mods. Elige Fabric, Quilt, Forge o NeoForge en «Jugar»."),
("Загрузчик: ", "Loader: ", "Завантажувач: ", "Cargador: "),
(" (меняется в «Играть»). Переключатель включает и выключает мод.", " (changed in “Play”). The switch turns a mod on or off.", " (змінюється в «Грати»). Перемикач вмикає і вимикає мод.", " (se cambia en «Jugar»). El interruptor activa o desactiva el mod."),
("Нет связи — нажми, чтобы повторить", "No connection — click to retry", "Немає зв'язку — натисни, щоб повторити", "Sin conexión: pulsa para reintentar"),
("Подожди…", "Wait…", "Зачекай…", "Espera…"),
("Поддерживается", "Supported", "Підтримується", "Compatible"),
("Поддерживается — включи, чтобы установить", "Supported — turn on to install", "Підтримується — увімкни, щоб встановити", "Compatible: actívalo para instalar"),
("Аккаунты", "Accounts", "Акаунти", "Cuentas"),
("Добавляй несколько аккаунтов и переключайся между ними", "Add several accounts and switch between them", "Додавай кілька акаунтів і перемикайся між ними", "Añade varias cuentas y cambia entre ellas"),
("Добавить аккаунт", "Add account", "Додати акаунт", "Añadir cuenta"),
("Офлайн-аккаунт работает без входа.\nСкин в нём не отображается.", "An offline account works without signing in.\nThe skin isn't shown in it.", "Офлайн-акаунт працює без входу.\nСкін у ньому не відображається.", "La cuenta sin conexión funciona sin iniciar sesión.\nNo muestra el skin."),
("Скин видно в одиночной игре и на серверах\nс поддержкой Ely.by.", "The skin is visible in singleplayer and on servers\nwith Ely.by support.", "Скін видно в одиночній грі та на серверах\nз підтримкою Ely.by.", "El skin se ve en un jugador y en servidores\ncon soporte de Ely.by."),
("Ник: от 3 до 16 символов, латиница, цифры и _.", "Nickname: 3 to 16 characters, Latin letters, digits and _.", "Нік: від 3 до 16 символів, латиниця, цифри та _.", "Apodo: de 3 a 16 caracteres, letras latinas, dígitos y _."),
("Введи ник или e-mail и пароль.", "Enter a nickname or e-mail and a password.", "Введи нік або e-mail і пароль.", "Escribe un apodo o e-mail y una contraseña."),
("Неверный ник/e-mail или пароль", "Wrong nickname/e-mail or password", "Невірний нік/e-mail або пароль", "Apodo/e-mail o contraseña incorrectos"),
("патч Ely.by скачался с ошибкой (контрольная сумма не совпала)", "the Ely.by patch downloaded with an error (checksum mismatch)", "патч Ely.by завантажився з помилкою (контрольна сума не збіглася)", "el parche de Ely.by se descargó con error (la suma de comprobación no coincide)"),
(": файл скачался повреждённым, попробуй ещё раз", ": the file downloaded corrupted, try again", ": файл завантажився пошкодженим, спробуй ще раз", ": el archivo se descargó dañado, inténtalo de nuevo"),
("по умолчанию", "default", "за замовчуванням", "predeterminado"),
("СКОРО", "SOON", "СКОРО", "PRONTO"),
("Удалить мод", "Delete mod", "Видалити мод", "Eliminar mod"),
(": удалён", ": deleted", ": видалено", ": eliminado"),
("Для Vanilla и OptiFine моды не нужны.\nВыбери загрузчик справа вверху: Fabric, Quilt, Forge или NeoForge.", "Mods aren't needed for Vanilla and OptiFine.\nPick a loader at the top right: Fabric, Quilt, Forge or NeoForge.", "Для Vanilla та OptiFine моди не потрібні.\nОбери завантажувач угорі праворуч: Fabric, Quilt, Forge або NeoForge.", "Vanilla y OptiFine no necesitan mods.\nElige un cargador arriba a la derecha: Fabric, Quilt, Forge o NeoForge."),
("Загружаю версии…", "Loading versions…", "Завантажую версії…", "Cargando versiones…"),
("Назад", "Back", "Назад", "Atrás"),
("Все версии игры", "All game versions", "Усі версії гри", "Todas las versiones del juego"),
("На сайте", "On the site", "На сайті", "En la web"),
("скачиваний", "downloads", "завантажень", "descargas"),
("Скачиваю", "Downloading", "Завантажую", "Descargando"),
("Готов к запуску", "Ready to launch", "Готово до запуску", "Listo para iniciar"),
("ЗАГРУЗКА…", "LOADING…", "ЗАВАНТАЖЕННЯ…", "CARGANDO…"),
("ИГРАТЬ", "PLAY", "ГРАТИ", "JUGAR"),
("Ely.by: вход и скин включены", "Ely.by: sign-in and skin enabled", "Ely.by: вхід і скін увімкнено", "Ely.by: inicio de sesión y skin activados"),
("Скачать OptiFine", "Download OptiFine", "Завантажити OptiFine", "Descargar OptiFine"),
("Установить из файла…", "Install from file…", "Встановити з файлу…", "Instalar desde archivo…"),
("NeoForge есть только для Minecraft 1.20.2 и новее.", "NeoForge only exists for Minecraft 1.20.2 and newer.", "NeoForge є лише для Minecraft 1.20.2 і новіших.", "NeoForge solo existe para Minecraft 1.20.2 y posteriores."),
("Ставлю ", "Installing ", "Встановлюю ", "Instalando "),
("Выбери скачанный OptiFine (.jar)", "Choose the downloaded OptiFine (.jar)", "Обери завантажений OptiFine (.jar)", "Elige el OptiFine descargado (.jar)"),
("Папка модов для загрузчика: ", "Mods folder for the loader: ", "Папка модів для завантажувача: ", "Carpeta de mods del cargador: "),
("Можно установить", "Can be installed", "Можна встановити", "Se puede instalar"),
("Нет для этой версии", "Not for this version", "Немає для цієї версії", "No para esta versión"),
("Обновить", "Update", "Оновити", "Actualizar"),
("Память, Java и список версий", "Memory, Java and version list", "Пам'ять, Java і список версій", "Memoria, Java y lista de versiones"),
("Тема лаунчера и фон", "Launcher theme and background", "Тема лаунчера і фон", "Tema y fondo del launcher"),
("Игра", "Game", "Гра", "Juego"),
("Оформление", "Appearance", "Оформлення", "Apariencia"),
("Поддержка", "Support", "Підтримка", "Soporte"),
("Telegram-канал", "Telegram channel", "Telegram-канал", "Canal de Telegram"),
("Telegram-помощь", "Telegram help", "Telegram-допомога", "Ayuda en Telegram"),
("Основной канал лаунчера: новости, обновления и релизы.", "The launcher's main channel: news, updates and releases.", "Основний канал лаунчера: новини, оновлення та релізи.", "El canal principal del launcher: noticias, actualizaciones y versiones."),
("Беседа лаунчера: общение, вопросы и находки.", "The launcher's chat: talk, questions and finds.", "Бесіда лаунчера: спілкування, питання та знахідки.", "El chat del launcher: charla, preguntas y hallazgos."),
("Помощь и связь с нами", "Help and contact", "Допомога та зв'язок", "Ayuda y contacto"),
("Связь", "Contact", "Зв'язок", "Contacto"),
("Помощь по лаунчеру, вопросы и сообщения об ошибках.", "Launcher help, questions and bug reports.", "Допомога з лаунчером, питання та повідомлення про помилки.", "Ayuda con el launcher, preguntas e informes de errores."),
("Открыть", "Open", "Відкрити", "Abrir"),
("Оперативная память: ", "Memory (RAM): ", "Оперативна пам'ять: ", "Memoria RAM: "),
(" ГБ", " GB", " ГБ", " GB"),
("Затемнение своего фона: ", "Custom background dimming: ", "Затемнення свого фону: ", "Oscurecimiento del fondo propio: "),
("Выбери картинку для фона", "Choose a background image", "Обери картинку для фону", "Elige una imagen de fondo"),
("Не поддерживается", "Not supported", "Не підтримується", "No compatible"),
("Можно обновить", "Can be updated", "Можна оновити", "Se puede actualizar"),
("Обновить до ", "Update to ", "Оновити до ", "Actualizar a "),
("Моды не работают в Vanilla и OptiFine", "Mods don't work in Vanilla and OptiFine", "Моди не працюють у Vanilla та OptiFine", "Los mods no funcionan en Vanilla y OptiFine"),
("Не поддерживается на ", "Not supported on ", "Не підтримується на ", "No compatible con "),
("Подожди, ещё проверяю версии…", "Wait, still checking versions…", "Зачекай, ще перевіряю версії…", "Espera, aún compruebo las versiones…"),
("Всё, что установлено, уже актуально", "Everything installed is already up to date", "Усе встановлене вже актуальне", "Todo lo instalado ya está actualizado"),
("Мои аккаунты: ", "My accounts: ", "Мої акаунти: ", "Mis cuentas: "),
("Офлайн", "Offline", "Офлайн", "Sin conexión"),
("Ник", "Nickname", "Нік", "Apodo"),
("Ник или e-mail на Ely.by", "Nickname or e-mail on Ely.by", "Нік або e-mail на Ely.by", "Apodo o e-mail en Ely.by"),
("Пароль", "Password", "Пароль", "Contraseña"),
("Войти", "Sign in", "Увійти", "Entrar"),
("Регистрация", "Sign up", "Реєстрація", "Registro"),
("Такой офлайн-аккаунт уже есть.", "This offline account already exists.", "Такий офлайн-акаунт уже є.", "Esa cuenta sin conexión ya existe."),
("Должен остаться хотя бы один аккаунт.", "At least one account must remain.", "Має залишитися хоча б один акаунт.", "Debe quedar al menos una cuenta."),
("Удалить аккаунт", "Delete account", "Видалити акаунт", "Eliminar cuenta"),
("Выбери моды", "Select mods", "Обери моди", "Elige mods"),
("Игра запущена", "Game launched", "Гру запущено", "Juego iniciado"),
("Ничего не найдено", "Nothing found", "Нічого не знайдено", "No se encontró nada"),
("Нет связи с Modrinth. Нажми, чтобы повторить.", "Can't reach Modrinth. Click to retry.", "Немає зв'язку з Modrinth. Натисни, щоб повторити.", "Sin conexión con Modrinth. Pulsa para reintentar."),
("выбери загрузчик модов", "choose a mod loader", "обери завантажувач модів", "elige un cargador de mods"),
(": скачиваю…", ": downloading…", ": завантажую…", ": descargando…"),
(": готово (", ": done (", ": готово (", ": listo ("),
("Удалить ", "Delete ", "Видалити ", "Eliminar "),
("Ищу моды…", "Searching for mods…", "Шукаю моди…", "Buscando mods…"),
("Нет связи с Modrinth.\nЗакрой и открой мод ещё раз.", "Can't reach Modrinth.\nClose and reopen the mod.", "Немає зв'язку з Modrinth.\nЗакрий і відкрий мод ще раз.", "Sin conexión con Modrinth.\nCierra y vuelve a abrir el mod."),
("Подожди, пока игра запустится, и только потом меняй загрузчик.", "Wait until the game starts, and only then change the loader.", "Зачекай, поки гра запуститься, і лише потім змінюй завантажувач.", "Espera a que el juego se inicie y solo entonces cambia el cargador."),
("Загрузчик", "Loader", "Завантажувач", "Cargador"),
("OptiFine для ", "OptiFine for ", "OptiFine для ", "OptiFine para "),
(" не установлен. Скачай его и поставь кнопкой «Установить из файла…» на вкладке «Играть».", " is not installed. Download it and install it with the “Install from file…” button on the “Play” tab.", " не встановлено. Завантаж його і встанови кнопкою «Встановити з файлу…» на вкладці «Грати».", " no está instalado. Descárgalo e instálalo con el botón «Instalar desde archivo…» en la pestaña «Jugar»."),
(" установился, но я не нашёл его версию. Загляни в launcher.log.", " was installed, but I couldn't find its version. Check launcher.log.", " встановився, але я не знайшов його версію. Зазирни в launcher.log.", " se instaló, pero no encontré su versión. Mira launcher.log."),
("OptiFine ставится поверх чистой игры. Сначала один раз запусти Vanilla ", "OptiFine is installed on top of a clean game. First run Vanilla ", "OptiFine ставиться поверх чистої гри. Спершу один раз запусти Vanilla ", "OptiFine se instala sobre el juego limpio. Primero ejecuta Vanilla "),
(", потом повтори.", ", then try again.", ", потім повтори.", ", luego repite."),
("Сейчас откроется установщик OptiFine.\n\nПуть к папке игры скопирован в буфер обмена: вставь его (Ctrl+V) в поле папки установщика и нажми Install.\n\nПотом выбери OptiFine и версию в списке.", "The OptiFine installer will open now.\n\nThe game folder path has been copied to the clipboard: paste it (Ctrl+V) into the installer's folder field and click Install.\n\nThen choose OptiFine and the version in the list.", "Зараз відкриється встановлювач OptiFine.\n\nШлях до папки гри скопійовано в буфер обміну: встав його (Ctrl+V) у поле папки встановлювача й натисни Install.\n\nПотім обери OptiFine та версію у списку.", "Ahora se abrirá el instalador de OptiFine.\n\nLa ruta de la carpeta del juego se copió al portapapeles: pégala (Ctrl+V) en el campo de carpeta del instalador y pulsa Install.\n\nLuego elige OptiFine y la versión en la lista."),
("Загружаю скин…", "Loading skin…", "Завантажую скін…", "Cargando skin…"),
("офлайн", "offline", "офлайн", "sin conexión"),
("Свой фон…", "Custom…", "Свій фон…", "Fondo propio…"),
("Удалить фон", "Remove background", "Видалити фон", "Eliminar fondo"),
("Все файлы", "All files", "Усі файли", "Todos los archivos"),
("Нет связи с Modrinth. Нажми на серый кружок, чтобы повторить.", "Can't reach Modrinth. Click the grey circle to retry.", "Немає зв'язку з Modrinth. Натисни на сірий кружечок, щоб повторити.", "Sin conexión con Modrinth. Pulsa el círculo gris para reintentar."),
("Удалить аккаунт ", "Delete account ", "Видалити акаунт ", "Eliminar la cuenta "),
("Удалить выбранные моды: ", "Delete the selected mods: ", "Видалити вибрані моди: ", "Eliminar los mods seleccionados: "),
(" шт.?", " pcs.?", " шт.?", " uds.?"),
("Не выбрана версия игры.", "No game version selected.", "Не вибрано версію гри.", "No se eligió la versión del juego."),
("Сначала войди в Ely.by на вкладке «Аккаунт».", "First sign in to Ely.by on the “Account” tab.", "Спершу увійди в Ely.by на вкладці «Акаунт».", "Primero inicia sesión en Ely.by en la pestaña «Cuenta»."),
("Не удалось найти или скачать Java.", "Could not find or download Java.", "Не вдалося знайти або завантажити Java.", "No se pudo encontrar ni descargar Java."),
("Проверяю вход Ely.by…", "Checking the Ely.by sign-in…", "Перевіряю вхід Ely.by…", "Comprobando el inicio de sesión de Ely.by…"),
("Ошибка запуска", "Launch error", "Помилка запуску", "Error de inicio"),
("Введи, чтобы найти…", "Type to search…", "Введи, щоб знайти…", "Escribe para buscar…"),
("Ely.by · скин", "Ely.by · skin", "Ely.by · скін", "Ely.by · skin"),
("выбран", "selected", "обрано", "seleccionado"),
(": ошибка — ", ": error — ", ": помилка — ", ": error — "),
(": не получилось удалить (", ": couldn't delete (", ": не вдалося видалити (", ": no se pudo eliminar ("),
("). Закрой игру и повтори.", "). Close the game and try again.", "). Закрий гру й повтори.", "). Cierra el juego y repite."),
("Эта версия мода не для ", "This mod version is not for ", "Ця версія моду не для ", "Esta versión del mod no es para "),
("Ничего не найдено.\nПопробуй другой запрос или выключи «Только совместимые».", "Nothing found.\nTry another query or turn off “Compatible only”.", "Нічого не знайдено.\nСпробуй інший запит або вимкни «Лише сумісні».", "No se encontró nada.\nPrueba otra búsqueda o desactiva «Solo compatibles»."),
("Не нашёл Java для установщика.", "Couldn't find Java for the installer.", "Не знайшов Java для встановлювача.", "No encontré Java para el instalador."),
("\nнет скина на Ely.by", "\non Ely.by", "\nнемає скіна на Ely.by", "\nen Ely.by"),
("Картинки", "Images", "Зображення", "Imágenes"),
("Картинки PNG и GIF", "PNG and GIF images", "Зображення PNG і GIF", "Imágenes PNG y GIF"),
("Моды (.jar)", "Mods (.jar)", "Моди (.jar)", "Mods (.jar)"),
("Скачиваю Java…", "Downloading Java…", "Завантажую Java…", "Descargando Java…"),
("Не найден файл Java:\n", "Java file not found:\n", "Не знайдено файл Java:\n", "No se encontró el archivo de Java:\n"),
("\n\nПодробности скопированы в буфер обмена и записаны в:\n", "\n\nDetails were copied to the clipboard and saved to:\n", "\n\nПодробиці скопійовано в буфер обміну й записано в:\n", "\n\nLos detalles se copiaron al portapapeles y se guardaron en:\n"),
("Ошибка", "Error", "Помилка", "Error"),
("Для Forge нет сборки под Minecraft ", "There is no Forge build for Minecraft ", "Для Forge немає збірки під Minecraft ", "No hay una versión de Forge para Minecraft "),
("Forge для ", "Forge for ", "Forge для ", "Forge para "),
(" не ставится автоматически, выбери версию новее.", " cannot be installed automatically, pick a newer version.", " не встановлюється автоматично, обери новішу версію.", " no se instala automáticamente, elige una versión más reciente."),
("Для NeoForge нужна свежая библиотека: pip install -U minecraft-launcher-lib, потом пересобери лаунчер.", "NeoForge needs a fresh library: pip install -U minecraft-launcher-lib, then rebuild the launcher.", "Для NeoForge потрібна свіжа бібліотека: pip install -U minecraft-launcher-lib, потім перезбери лаунчер.", "NeoForge necesita una biblioteca reciente: pip install -U minecraft-launcher-lib, y luego recompila el launcher."),
("Установлен", "Installed", "Встановлено", "Instalado"),
("Есть новая версия", "A new version is available", "Є нова версія", "Hay una versión nueva"),
("Проверяю…", "Checking…", "Перевіряю…", "Comprobando…"),
("Не для ", "Not for ", "Не для ", "No para "),
("Заменить", "Replace", "Замінити", "Reemplazar"),
("Установить", "Install", "Встановити", "Instalar"),
(": выключен", ": turned off", ": вимкнено", ": desactivado"),
(": включён", ": turned on", ": увімкнено", ": activado"),
(": не получилось (", ": failed (", ": не вийшло (", ": falló ("),
(": под ", ": for ", ": для ", ": para "),
(" этого мода нет", " has no such mod version", " цього моду немає", " no tiene este mod"),
("Патч скинов Ely.by не поставился, запускаю без него", "The Ely.by skin patch wasn't installed, launching without it", "Патч скінів Ely.by не встановився, запускаю без нього", "No se instaló el parche de skins de Ely.by, inicio sin él"),
(") этого мода нет", ") has no such mod version", ") цього моду немає", ") no tiene este mod"),
("Можно установить на ", "Can be installed on ", "Можна встановити на ", "Se puede instalar en "),
("Нет для ", "Not available for ", "Немає для ", "No hay para "),
("Не получилось открыть картинку:\n", "Couldn't open the image:\n", "Не вдалося відкрити картинку:\n", "No se pudo abrir la imagen:\n"),
("Сессия Ely.by недействительна, войди заново на вкладке «Аккаунт».\n(", "The Ely.by session is invalid, sign in again on the “Account” tab.\n(", "Сесія Ely.by недійсна, увійди знову на вкладці «Акаунт».\n(", "La sesión de Ely.by no es válida, vuelve a iniciar sesión en la pestaña «Cuenta».\n("),
("Повторить", "Retry", "Повторити", "Reintentar"),
("Язык интерфейса", "Interface language", "Мова інтерфейсу", "Idioma de la interfaz"),
("Русский", "Русский", "Русский", "Русский"),
("Українська", "Українська", "Українська", "Українська"),
("Ресурспаки", "Resource packs", "Ресурспаки", "Paquetes de recursos"),
("Релизы", "Releases", "Релізи", "Estables"),
("Снапшоты", "Snapshots", "Снапшоти", "Snapshots"),
("Старые", "Old", "Старі", "Antiguas"),
("Все", "All", "Усі", "Todas"),
("снапшот", "snapshot", "снапшот", "snapshot"),
("бета", "beta", "бета", "beta"),
("альфа", "alpha", "альфа", "alfa"),
("Старые версии (Beta, Alpha)", "Old versions (Beta, Alpha)", "Старі версії (Beta, Alpha)", "Versiones antiguas (Beta, Alpha)"),
("Ресурспаки · зелёная галочка: пак можно установить", "Resource packs · green check: the pack can be installed", "Ресурспаки · зелена галочка: пак можна встановити", "Paquetes de recursos · marca verde: el paquete se puede instalar"),
(": нет версии под ", ": no version for ", ": немає версії під ", ": no hay versión para "),
("Установлено: ", "Installed: ", "Встановлено: ", "Instalados: "),
("Выбрано: ", "Selected: ", "Вибрано: ", "Seleccionados: "),
("Выбрать все", "Select all", "Вибрати все", "Seleccionar todo"),
("Снять выбор", "Clear selection", "Зняти вибір", "Quitar selección"),
("Папка модов пуста", "The mods folder is empty", "Папка модів порожня", "La carpeta de mods está vacía"),
("Нажми «Добавить» или найди моды во вкладке Modrinth", "Press “Add” or find mods in the Modrinth tab", "Натисни «Додати» або знайди моди у вкладці Modrinth", "Pulsa «Añadir» o busca mods en la pestaña Modrinth"),
("Проверяю обновления…", "Checking for updates…", "Перевіряю оновлення…", "Buscando actualizaciones…"),
("Все моды актуальны", "All mods are up to date", "Усі моди актуальні", "Todos los mods están al día"),
("Обновляю: ", "Updating: ", "Оновлюю: ", "Actualizando: "),
("Обновлено модов: ", "Mods updated: ", "Оновлено модів: ", "Mods actualizados: "),
("Не удалось проверить обновления: нет связи с Modrinth.", "Couldn't check for updates: can't reach Modrinth.", "Не вдалося перевірити оновлення: немає зв'язку з Modrinth.", "No se pudo buscar actualizaciones: sin conexión con Modrinth."),
("Найдены обновления: ", "Updates found: ", "Знайдено оновлення: ", "Actualizaciones encontradas: "),
("Обновить", "Update", "Оновити", "Actualizar"),
("Обновить моды", "Update mods", "Оновити моди", "Actualizar mods"),
("Старые файлы будут заменены новыми. Моды не с Modrinth не трогаем.", "Old files will be replaced with new ones. Mods not from Modrinth are left alone.", "Старі файли буде замінено новими. Моди не з Modrinth не чіпаємо.", "Los archivos antiguos se sustituirán por los nuevos. Los mods que no son de Modrinth no se tocan."),
(", ещё ", ", and ", ", ще ", ", y "),
("Обновить всё", "Update all", "Оновити все", "Actualizar todo"),
("Обновление не требуется", "No update needed", "Оновлення не потрібне", "No hace falta actualizar"),
("Можно обновить", "Can update", "Можна оновити", "Se puede actualizar"),
("Нет на Modrinth", "Not on Modrinth", "Немає на Modrinth", "No está en Modrinth"),
("Скачиваю", "Downloading", "Завантажую", "Descargando"),
("Клик по моду выбирает его", "Click a mod to select it", "Клік по моду вибирає його", "Pulsa un mod para seleccionarlo"),
]

_I18N_ROWS += [
    ("Новогодняя", "New Year", "Новорічна", "Año Nuevo"),
    ("Инструкция", "Guide", "Інструкція", "Guía"),
    ("Далее", "Next", "Далі", "Siguiente"),
    ("Назад", "Back", "Назад", "Atrás"),
    ("Начать", "Get started", "Почати", "Empezar"),
    ("Пропустить", "Skip", "Пропустити", "Saltar"),
    ("Папка ресурспаков игры", "Game resource packs folder", "Папка ресурспаків гри", "Carpeta de paquetes de recursos"),
    ("Папка ресурспаков пуста", "The resource packs folder is empty", "Папка ресурспаків порожня",
     "La carpeta de paquetes de recursos está vacía"),
    ("Нажми «Добавить» или найди ресурспаки во вкладке Modrinth",
     "Press “Add” or find resource packs on the Modrinth tab",
     "Натисни «Додати» або знайди ресурспаки у вкладці Modrinth",
     "Pulsa «Añadir» o busca paquetes en la pestaña Modrinth"),
    ("Включить ресурспак можно в самой игре: Настройки → Ресурспаки",
     "Enable a pack in the game itself: Options → Resource Packs",
     "Увімкнути ресурспак можна в самій грі: Налаштування → Ресурспаки",
     "Activa un paquete en el propio juego: Opciones → Paquetes de recursos"),
    ("Найти на Modrinth", "Find on Modrinth", "Знайти на Modrinth", "Buscar en Modrinth"),
    ("Ресурспак · zip", "Resource pack · zip", "Ресурспак · zip", "Paquete de recursos · zip"),
    ("Выбери ресурспаки", "Choose resource packs", "Обери ресурспаки", "Elige paquetes de recursos"),
    ("Ресурспаки (.zip)", "Resource packs (.zip)", "Ресурспаки (.zip)", "Paquetes de recursos (.zip)"),
]

# Инструкция: (значок, заголовок, текст), каждый на четырёх языках (ru, en, uk, es)
GUIDE_STEPS = [
    ("logo",
     ("Добро пожаловать в Ember Launcher", "Welcome to Ember Launcher", "Ласкаво просимо до Ember Launcher",
      "Te damos la bienvenida a Ember Launcher"),
     ("Это свой лаунчер для Minecraft Java Edition: игра, моды, ресурспаки и Modrinth в одном окне.\n"
      "Покажем главное за минуту.",
      "A custom launcher for Minecraft Java Edition: the game, mods, resource packs and Modrinth in one window.\n"
      "Here is a one-minute tour.",
      "Власний лаунчер для Minecraft Java Edition: гра, моди, ресурспаки та Modrinth в одному вікні.\n"
      "Покажемо головне за хвилину.",
      "Un launcher propio para Minecraft Java Edition: juego, mods, paquetes de recursos y Modrinth en una ventana.\n"
      "Un recorrido de un minuto.")),
    ("play",
     ("Как играть", "How to play", "Як грати", "Cómo jugar"),
     ("Выбери аккаунт, загрузчик (Vanilla, Fabric, Quilt, Forge, NeoForge, OptiFine) и версию игры, потом нажми «ИГРАТЬ».\n"
      "Нужные файлы игры лаунчер скачает сам, поэтому первый запуск займёт время.",
      "Pick an account, a loader (Vanilla, Fabric, Quilt, Forge, NeoForge, OptiFine) and a game version, then press PLAY.\n"
      "The launcher downloads the game files itself, so the first start takes a while.",
      "Обери акаунт, завантажувач (Vanilla, Fabric, Quilt, Forge, NeoForge, OptiFine) і версію гри, потім натисни «ГРАТИ».\n"
      "Потрібні файли гри лаунчер завантажить сам, тому перший запуск триватиме довше.",
      "Elige una cuenta, un cargador (Vanilla, Fabric, Quilt, Forge, NeoForge, OptiFine) y una versión, y pulsa JUGAR.\n"
      "El launcher descarga los archivos del juego por sí solo, así que el primer inicio tarda un poco.")),
    ("mods",
     ("Моды и ресурспаки", "Mods and resource packs", "Моди та ресурспаки", "Mods y paquetes de recursos"),
     ("«Добавить» копирует файлы .jar в папку модов. Отмечай моды галочками и удаляй их, а «Обновить всё» ищет новые версии через Modrinth.\n"
      "Вкладка «Ресурспаки» вверху страницы работает так же для .zip-паков.",
      "“Add” copies .jar files into the mods folder. Tick mods to select and delete them, and “Update all” looks for new versions via Modrinth.\n"
      "The “Resource packs” tab at the top of the page works the same way for .zip packs.",
      "«Додати» копіює файли .jar у папку модів. Познач моди галочками й видаляй їх, а «Оновити все» шукає нові версії через Modrinth.\n"
      "Вкладка «Ресурспаки» вгорі сторінки працює так само для .zip-паків.",
      "«Añadir» copia archivos .jar a la carpeta de mods. Marca mods para seleccionarlos y borrarlos; «Actualizar todo» busca versiones nuevas en Modrinth.\n"
      "La pestaña «Paquetes de recursos» de arriba funciona igual con paquetes .zip.")),
    ("globe",
     ("Каталог Modrinth", "The Modrinth catalog", "Каталог Modrinth", "El catálogo de Modrinth"),
     ("Каталог модов и ресурспаков прямо в лаунчере. Зелёная галочка значит, что мод подходит под выбранные загрузчик и версию игры. Ставится одним нажатием.",
      "A catalog of mods and resource packs right inside the launcher. A green tick means the mod fits your chosen loader and game version. Install with one click.",
      "Каталог модів і ресурспаків просто в лаунчері. Зелена галочка означає, що мод підходить під обрані завантажувач і версію гри. Встановлюється одним натисканням.",
      "Un catálogo de mods y paquetes de recursos dentro del launcher. La marca verde indica que encaja con tu cargador y versión. Se instala con un clic.")),
    ("bolt",
     ("Оптимизация и Bedrock", "Optimization and Bedrock", "Оптимізація та Bedrock", "Optimización y Bedrock"),
     ("«Оптимизация» включает переключателями моды, которые добавляют FPS. «Bedrock» запускает установленную Bedrock Edition и импортирует аддоны (.mcpack, .mcaddon) в Windows.",
      "“Optimization” turns FPS-boosting mods on with switches. “Bedrock” launches the installed Bedrock Edition and imports add-ons (.mcpack, .mcaddon) on Windows.",
      "«Оптимізація» вмикає перемикачами моди, що додають FPS. «Bedrock» запускає встановлену Bedrock Edition та імпортує аддони (.mcpack, .mcaddon) у Windows.",
      "«Optimización» activa con interruptores mods que suben los FPS. «Bedrock» inicia la Bedrock Edition instalada e importa complementos (.mcpack, .mcaddon) en Windows.")),
    ("user",
     ("Аккаунты и скины", "Accounts and skins", "Акаунти та скіни", "Cuentas y skins"),
     ("Играй с обычным ником (офлайн) или войди через Ely.by, чтобы был свой скин. Можно держать несколько аккаунтов и быстро переключаться между ними.",
      "Play with a regular offline nickname or sign in with Ely.by to get your own skin. You can keep several accounts and switch between them quickly.",
      "Грай зі звичайним ніком (офлайн) або увійди через Ely.by, щоб мати свій скін. Можна тримати кілька акаунтів і швидко перемикатися.",
      "Juega con un nick sin conexión o inicia sesión con Ely.by para tener tu skin. Puedes guardar varias cuentas y cambiar rápido entre ellas.")),
    ("gear",
     ("Настройки и оформление", "Settings and appearance", "Налаштування та оформлення", "Ajustes y apariencia"),
     ("Память, Java и список версий игры. На вкладке «Оформление» темы (есть Новогодняя со снегом) и фоны, можно поставить свою картинку. Кнопка «Поддержка» ведёт в Telegram, а кнопка «?» снова открывает эту инструкцию.",
      "Memory, Java and the game version list. The Appearance tab has themes (including a New Year one with snow) and backgrounds, and you can use your own picture. The Support button opens Telegram, and the ? button opens this guide again.",
      "Пам'ять, Java і список версій гри. На вкладці «Оформлення» теми (є Новорічна зі снігом) і фони, можна поставити свою картинку. Кнопка «Підтримка» веде в Telegram, а кнопка «?» знову відкриває цю інструкцію.",
      "Memoria, Java y la lista de versiones. En la pestaña Apariencia hay temas (incluido uno de Año Nuevo con nieve) y fondos, y puedes usar tu propia imagen. El botón Soporte abre Telegram y el botón ? vuelve a abrir esta guía.")),
]
for _ic, _t, _b in GUIDE_STEPS:
    _I18N_ROWS.append(_t)
    _I18N_ROWS.append(_b)

_I18N_ROWS += [
    ("Что нового", "What's new", "Що нового", "Novedades"),
    ("Отлично", "Great", "Чудово", "Genial"),
]

# Что нового: версия -> список (значок, заголовок, текст), каждый на четырёх языках (ru, en, uk, es)
CHANGELOG = {
    "5.12.43": [
        ("gear",
         ("Мелодия в лаунчере", "Launcher music", "Мелодія в лаунчері", "Música en el launcher"),
         ("В «Настройки → Звук» появилась галочка, которая включает и выключает фоновую мелодию лаунчера. По умолчанию она включена, а рядом есть небольшой ползунок громкости. Когда запускается игра, мелодия замолкает и возвращается после её закрытия.",
          "Settings → Sound now has a checkbox that turns the launcher's background music on and off. It is on by default, and a small volume slider sits next to it. When the game starts the music stops, and it comes back after the game closes.",
          "У «Налаштування → Звук» з'явилася галочка, яка вмикає й вимикає фонову мелодію лаунчера. За замовчуванням вона ввімкнена, а поруч є невеликий повзунок гучності. Коли запускається гра, мелодія замовкає й повертається після її закриття.",
          "En Ajustes → Sonido hay una casilla que activa y desactiva la música de fondo del launcher. Viene activada por defecto y a su lado hay un pequeño control de volumen. Cuando se inicia el juego la música se detiene y vuelve al cerrarlo.")),
        ("gear",
         ("Громкость звука открытия", "Opening sound volume", "Гучність звуку відкриття", "Volumen del sonido de apertura"),
         ("У звука, который играет при открытии лаунчера, теперь есть свой ползунок громкости. Он стоит во вкладке «Звук», рядом с выбором звука приветствия: после выбора громкости звук один раз проигрывается для проверки.",
          "The sound that plays when the launcher opens now has its own volume slider. It is in the Sound tab next to the welcome sound choice: after you set the volume, the sound plays once so you can check it.",
          "У звуку, який грає під час відкриття лаунчера, тепер є свій повзунок гучності. Він стоїть у вкладці «Звук» поруч із вибором звуку привітання: після вибору гучності звук один раз програється для перевірки.",
          "El sonido que suena al abrir el launcher ahora tiene su propio control de volumen. Está en la pestaña Sonido, junto a la elección del sonido de bienvenida: al ajustarlo, el sonido suena una vez para comprobarlo.")),
    ],
    "5.0.0": [
        ("gear",
         ("Правки нового интерфейса", "New interface fixes", "Правки нового інтерфейсу", "Ajustes de la nueva interfaz"),
         ("Верхняя линия панели стала ровной и больше не обрывается за кнопками. При смене интерфейса поле «Доп. аргументы Java» не улетает, а его рамка не пропадает.",
          "The line on top of the panel is now even and no longer cut off behind the buttons. When you switch the interface, the Java arguments field no longer jumps away and its border stays.",
          "Верхня лінія панелі стала рівною й більше не обривається за кнопками. Під час зміни інтерфейсу поле «Дод. аргументи Java» не відлітає, а його рамка не зникає.",
          "La línea superior del panel ahora es uniforme y ya no se corta tras los botones. Al cambiar de interfaz, el campo de argumentos de Java no salta y su borde no desaparece.")),
    ],
    "4.86.21": [
        ("user",
         ("3D-скин", "3D skin", "3D-скін", "Skin en 3D"),
         ("Скин на странице «Играть» теперь объёмный: потяни его мышью, чтобы покрутить, он ещё немного раскручивается по инерции.",
          "The skin on the Play page is now 3D: drag it with the mouse to rotate it, and it keeps spinning a little by inertia.",
          "Скін на сторінці «Грати» тепер об'ємний: потягни його мишею, щоб покрутити, він ще трохи розкручується за інерцією.",
          "El skin de la página «Jugar» ahora es en 3D: arrástralo con el ratón para girarlo y sigue girando un poco por inercia.")),
        ("gear",
         ("Новый интерфейс", "New interface", "Новий інтерфейс", "Nueva interfaz"),
         ("Необязательная новая раскладка: меню переезжает из левой панели наверх, кнопки стали плавающими таблетками с красной чертой у выбранной, у страниц красная рамка, а панели и кнопки скруглённее. По умолчанию выключено; включается в «Настройки → Игра», окно при этом плавно подрастает.",
          "An optional new layout: the menu moves from the left panel to the top, buttons become floating pills with a red underline for the selected one, pages get a red frame, and panels and buttons are rounder. Off by default; turn it on in Settings → Game, and the window smoothly grows.",
          "Необов'язкове нове розташування: меню переїжджає з лівої панелі нагору, кнопки стали плаваючими таблетками з червоною рискою в обраної, сторінки мають червону рамку, а панелі й кнопки заокругленіші. За замовчуванням вимкнено; вмикається в «Налаштування → Гра», вікно при цьому плавно підростає.",
          "Una nueva disposición opcional: el menú pasa del panel izquierdo a la parte superior, los botones son píldoras flotantes con una línea roja en la seleccionada, las páginas tienen un marco rojo y los paneles y botones son más redondeados. Desactivado por defecto; actívalo en Ajustes → Juego y la ventana crece suavemente.")),
        ("logo",
         ("Новое стартовое меню", "New start menu", "Нове стартове меню", "Nuevo menú de inicio"),
         ("Необязательное меню: размытый фон, карточка с кнопками разделов, внизу Discord и Telegram. По умолчанию выключено; включается в «Настройки → Игра». Вернуться на него можно, нажав на куб слева вверху.",
          "An optional menu: blurred background, a card with section buttons, Discord and Telegram at the bottom. Off by default; turn it on in Settings → Game. Click the cube at the top left to come back to it.",
          "Необов'язкове меню: розмите тло, картка з кнопками розділів, унизу Discord і Telegram. За замовчуванням вимкнено; вмикається в «Налаштування → Гра». Повернутися на нього можна, натиснувши на куб угорі ліворуч.",
          "Un menú opcional: fondo borroso, una tarjeta con botones de secciones y, abajo, Discord y Telegram. Desactivado por defecto; actívalo en Ajustes → Juego. Pulsa el cubo de arriba a la izquierda para volver.")),
        ("mods",
         ("Fabric от 1.0.0", "Fabric from 1.0.0", "Fabric від 1.0.0", "Fabric desde 1.0.0"),
         ("В обычном списке версий Fabric теперь есть и старые релизы, начиная с 1.0.0. Для версий до 1.14 лаунчер сам ставит Legacy Fabric.",
          "The regular Fabric version list now includes old releases starting from 1.0.0. For versions before 1.14 the launcher installs Legacy Fabric by itself.",
          "У звичайному списку версій Fabric тепер є й старі релізи, починаючи з 1.0.0. Для версій до 1.14 лаунчер сам ставить Legacy Fabric.",
          "La lista normal de versiones de Fabric ahora incluye lanzamientos antiguos desde la 1.0.0. Para versiones anteriores a la 1.14 el launcher instala Legacy Fabric por sí mismo.")),
        ("update",
         ("Исправлено пустое окно «Что нового»", "Fixed the empty What's new window", "Виправлено порожнє вікно «Що нового»", "Corregida la ventana vacía «Novedades»"),
         ("Раньше рамка открывалась без списка, если для версии не было записи. Теперь она всегда показывает изменения, а высота подстраивается под их число.",
          "The window used to open with no list when a version had no entry. Now it always shows the changes, and its height adapts to their number.",
          "Раніше рамка відкривалася без списку, якщо для версії не було запису. Тепер вона завжди показує зміни, а висота підлаштовується під їх кількість.",
          "Antes la ventana se abría sin lista si la versión no tenía entrada. Ahora siempre muestra los cambios y su altura se adapta a su número.")),
        ("gear",
         ("Исправления ошибок", "Bug fixes", "Виправлення помилок", "Corrección de errores"),
         ("Проверил код лаунчера: ошибок синтаксиса нет. Сообщение об ошибке при установке Fabric теперь понятнее, а список версий не ломается без интернета.",
          "Checked the launcher code: no syntax errors. The Fabric install error message is clearer now, and the version list no longer breaks offline.",
          "Перевірив код лаунчера: помилок синтаксису немає. Повідомлення про помилку під час встановлення Fabric тепер зрозуміліше, а список версій не ламається без інтернету.",
          "Revisé el código del launcher: sin errores de sintaxis. El mensaje de error al instalar Fabric es más claro y la lista de versiones ya no falla sin internet.")),
    ],
    "4.85.0": [
        (("update"),
         ("Кнопка «Что нового»", "What's new button", "Кнопка «Що нового»", "Botón «Novedades»"),
         ("В настройках рядом с «?» появился значок обновления: список изменений можно открыть в любой момент.",
          "Next to ? in Settings there is now an update icon: open the list of changes any time.",
          "У налаштуваннях поруч із «?» з'явився значок оновлення: список змін можна відкрити будь-коли.",
          "Junto al ? en Ajustes hay un icono de actualización: abre la lista de cambios cuando quieras.")),
        (("globe"),
         ("Вкладка «Поддержка»", "Support tab", "Вкладка «Підтримка»", "Pestaña «Soporte»"),
         ("Теперь это отдельная вкладка, как «Оформление»: внутри все ссылки на помощь и новости.",
          "It is now a tab of its own, like Appearance: all the help and news links are inside.",
          "Тепер це окрема вкладка, як «Оформлення»: усередині всі посилання на допомогу й новини.",
          "Ahora es una pestaña propia, como Apariencia: dentro están todos los enlaces de ayuda y noticias.")),
        (("bolt"),
         ("Канал лаунчера в Telegram", "Launcher channel on Telegram", "Канал лаунчера в Telegram",
          "Canal del launcher en Telegram"),
         ("Основной канал с новостями и релизами: t.me/ember_launcher.",
          "The main channel with news and releases: t.me/ember_launcher.",
          "Основний канал з новинами та релізами: t.me/ember_launcher.",
          "El canal principal con noticias y versiones: t.me/ember_launcher.")),
        (("user"),
         ("Discord для общения", "Discord for chatting", "Discord для спілкування", "Discord para charlar"),
         ("Беседа лаунчера в Discord: заходи, спрашивай и делись находками.",
          "The launcher's Discord chat: drop in, ask questions and share finds.",
          "Бесіда лаунчера в Discord: заходь, питай і ділися знахідками.",
          "El chat del launcher en Discord: pasa, pregunta y comparte hallazgos.")),
    ],
    "4.84.0": [
        ("bedrock",
         ("Ресурспаки в «Модах»", "Resource packs in Mods", "Ресурспаки в «Модах»", "Paquetes de recursos en Mods"),
         ("Новая вкладка рядом с модами: добавляй, выбирай и удаляй .zip-паки или ищи их на Modrinth.",
          "A new tab next to mods: add, select and delete .zip packs, or find them on Modrinth.",
          "Нова вкладка поруч із модами: додавай, вибирай і видаляй .zip-паки або шукай їх на Modrinth.",
          "Una pestaña nueva junto a los mods: añade, selecciona y borra paquetes .zip, o búscalos en Modrinth.")),
        ("logo",
         ("Новогодняя тема", "New Year theme", "Новорічна тема", "Tema de Año Nuevo"),
         ("Хвойный фон, красный акцент и падающий снег. Включается в «Настройки → Оформление».",
          "A pine-green look with a red accent and falling snow. Enable it in Settings → Appearance.",
          "Хвойний фон, червоний акцент і сніг, що падає. Вмикається в «Налаштування → Оформлення».",
          "Fondo de pino, acento rojo y nieve cayendo. Se activa en Ajustes → Apariencia.")),
        ("help",
         ("Инструкция по лаунчеру", "Launcher guide", "Інструкція до лаунчера", "Guía del launcher"),
         ("Короткий тур при первом запуске. Открыть его снова можно кнопкой «?» в настройках.",
          "A short tour on first launch. Open it again with the ? button in Settings.",
          "Короткий тур під час першого запуску. Відкрити його знову можна кнопкою «?» в налаштуваннях.",
          "Un recorrido corto en el primer inicio. Ábrelo de nuevo con el botón ? en Ajustes.")),
        ("globe",
         ("Кнопка «Поддержка»", "Support button", "Кнопка «Підтримка»", "Botón «Soporte»"),
         ("В настройках: быстрый переход в Telegram с помощью по лаунчеру.",
          "In Settings: a quick link to the launcher's help chat on Telegram.",
          "У налаштуваннях: швидкий перехід у Telegram з допомогою щодо лаунчера.",
          "En Ajustes: acceso rápido a la ayuda del launcher en Telegram.")),
        ("gear",
         ("Плавность и значки", "Smoother pages and icons", "Плавність і значки", "Transiciones e iconos"),
         ("Страницы плавно выезжают при смене раздела, а значки боковой панели перерисованы.",
          "Pages slide in smoothly when you switch sections, and the sidebar icons were redrawn.",
          "Сторінки плавно виїжджають під час зміни розділу, а значки бічної панелі перемальовано.",
          "Las páginas se deslizan al cambiar de sección y los iconos de la barra lateral se redibujaron.")),
    ],
}
_I18N_ROWS += [
    ("Выбери раздел, чтобы начать", "Pick a section to begin", "Обери розділ, щоб почати", "Elige una sección para empezar"),
    ("Новое стартовое меню", "New start menu", "Нове стартове меню", "Nuevo menú de inicio"),
    ("Новый интерфейс", "New interface", "Новий інтерфейс", "Nueva interfaz"),
    ("Тяни, чтобы покрутить", "Drag to rotate", "Тягни, щоб покрутити", "Arrastra para girar"),
    ("Беседа лаунчера", "Launcher chat", "Бесіда лаунчера", "Chat del launcher"),
    ("Канал лаунчера", "Launcher channel", "Канал лаунчера", "Canal del launcher"),
    ("Техподдержка", "Tech support", "Техпідтримка", "Soporte técnico"),
    ("Звук", "Sound", "Звук", "Sonido"),
    ("Мелодия и звуки", "Music and sounds", "Мелодія та звуки", "Música y sonidos"),
    ("Фоновая мелодия", "Background music", "Фонова мелодія", "Música de fondo"),
    ("Мелодия в лаунчере", "Launcher music", "Мелодія в лаунчері", "Música del launcher"),
    ("Громкость мелодии", "Music volume", "Гучність мелодії", "Volumen de la música"),
    ("Звук приветствия", "Welcome sound", "Звук привітання", "Sonido de bienvenida"),
    ("Громкость звука приветствия", "Welcome sound volume", "Гучність звуку привітання",
     "Volumen del sonido de bienvenida"),
    ("Файл мелодии не найден. Положи ember_music.mp3 рядом с лаунчером.",
     "Music file not found. Put ember_music.mp3 next to the launcher.",
     "Файл мелодії не знайдено. Поклади ember_music.mp3 поруч із лаунчером.",
     "No se encontró el archivo de música. Pon ember_music.mp3 junto al launcher."),
]
_I18N_ROWS.append(("Список изменений для этой версии пока пуст.", "The change list for this version is empty for now.",
                   "Список змін для цієї версії поки порожній.", "La lista de cambios de esta versión está vacía por ahora."))
for _items in CHANGELOG.values():
    for _ic, _t, _b in _items:
        _I18N_ROWS.append(_t)
        _I18N_ROWS.append(_b)

LANGS = [("ru", "Русский"), ("en", "English"), ("uk", "Українська"), ("es", "Español")]
LANG = "ru"
TR = {c: {row[0]: row[i] for row in _I18N_ROWS} for c, i in (("en", 1), ("uk", 2), ("es", 3))}
_FRAGS = {c: sorted((k for k in t if len(k) >= 3), key=len, reverse=True) for c, t in TR.items()}
# надписи, где слова меняются местами: обычной подстановкой кусков их не перевести
PATTERNS = {
    "en": [
        (re.compile(r"^Для (.+) версий нет\.\nВключи «Все версии игры», чтобы посмотреть остальные\.$"),
         'No versions for \\1.\nTurn on “All game versions” to see the rest.'),
        (re.compile(r"^У (.+)\nнет скина на Ely\.by$"), "No skin for \\1\non Ely.by"),
        (re.compile(r"^(.+): под (.+) \((.+)\) этого мода нет$"), "\\1: no version of this mod for \\2 (\\3)"),
    ],
    "uk": [
        (re.compile(r"^Для (.+) версий нет\.\nВключи «Все версии игры», чтобы посмотреть остальные\.$"),
         "Для \\1 версій немає.\nУвімкни «Усі версії гри», щоб побачити решту."),
        (re.compile(r"^У (.+)\nнет скина на Ely\.by$"), "У \\1\nнемає скіна на Ely.by"),
        (re.compile(r"^(.+): под (.+) \((.+)\) этого мода нет$"), "\\1: цього моду немає для \\2 (\\3)"),
    ],
    "es": [
        (re.compile(r"^Для (.+) версий нет\.\nВключи «Все версии игры», чтобы посмотреть остальные\.$"),
         "No hay versiones para \\1.\nActiva «Todas las versiones del juego» para ver el resto."),
        (re.compile(r"^У (.+)\nнет скина на Ely\.by$"), "No hay skin para \\1\nen Ely.by"),
        (re.compile(r"^(.+): под (.+) \((.+)\) этого мода нет$"), "\\1: este mod no existe para \\2 (\\3)"),
    ],
}
_CYR = re.compile(r"[А-Яа-яЁё]")
_TR_CACHE = {}


def set_language(code):
    global LANG
    LANG = code if code in dict(LANGS) else "ru"
    _TR_CACHE.clear()


def tr(s):
    """Перевод надписи на выбранный язык. Русский оригинал возвращается как есть."""
    if LANG == "ru" or not isinstance(s, str) or not _CYR.search(s):
        return s
    key = (LANG, s)
    hit = _TR_CACHE.get(key)
    if hit is not None:
        return hit
    table = TR.get(LANG, {})
    out = table.get(s)
    if out is None:
        for rx, tpl in PATTERNS.get(LANG, ()):
            m = rx.match(s)
            if m:
                out = m.expand(tpl)
                break
    if out is None:  # составная надпись (например, «Моды для Fabric · …»): переводим по кускам
        out = s
        for k in _FRAGS.get(LANG, ()):
            if k in out:
                out = out.replace(k, table[k])
    if len(_TR_CACHE) > 4000:
        _TR_CACHE.clear()
    _TR_CACHE[key] = out
    return out


# Перевод подключён на самом низком уровне: любой текст на canvas и в окнах проходит через tr()
_cv_create_text = tk.Canvas.create_text
_cv_itemconfigure = tk.Canvas.itemconfigure


def _create_text(self, *a, **kw):
    if "text" in kw:
        kw["text"] = tr(kw["text"])
    return _cv_create_text(self, *a, **kw)


def _itemconfigure(self, tagOrId, cnf=None, **kw):
    if "text" in kw:
        kw["text"] = tr(kw["text"])
    if isinstance(cnf, dict) and "text" in cnf:
        cnf = dict(cnf, text=tr(cnf["text"]))
    return _cv_itemconfigure(self, tagOrId, cnf, **kw)


tk.Canvas.create_text = _create_text
tk.Canvas.itemconfigure = tk.Canvas.itemconfig = _itemconfigure


def _wrap_msg(fn):
    def wrapper(title=None, message=None, *a, **kw):
        return fn(tr(title), tr(message), *a, **kw)
    return wrapper


def dark_titlebar(win):
    """Чёрная полоса заголовка и кроваво-красное название (Windows 11; на Windows 10 станет хотя бы тёмной)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id()) or win.winfo_id()
        dwm = ctypes.windll.dwmapi.DwmSetWindowAttribute

        def put(attr, val):
            v = ctypes.c_int(val)
            dwm(hwnd, attr, ctypes.byref(v), ctypes.sizeof(v))
        put(20, 1)         # тёмный режим: белые кнопки окна
        put(35, 0x000000)  # цвет полосы заголовка (0x00BBGGRR)
        put(34, 0x000000)  # цвет рамки
        put(36, 0x1010C8)  # цвет названия: кроваво-красный (RGB 200,16,16)
    except Exception:
        pass


WELCOME_SOUNDS = [("ember", "Ember"), ("bell", "Колокол"), ("crystal", "Кристалл"), ("gong", "Гонг"),
                  ("fire", "Пламя"), ("off", "Выкл")]
SOUND_KEYS = [k for k, _ in WELCOME_SOUNDS]


WELCOME_DUR = {"ember": 3.7, "bell": 4.2, "crystal": 3.4, "gong": 4.2, "fire": 3.6}
WELCOME_REV = 2  # меняется, если поменялся сам звук: кэш на диске пересчитается


def make_welcome_wav(kind="ember"):
    """Звуки приветствия считаются кодом (файлы не нужны). kind: ember, bell, crystal, gong, fire."""
    import io
    import struct
    import wave
    sr = 22050
    dur = WELCOME_DUR.get(kind, 3.7)
    n = int(sr * dur)
    buf = [0.0] * n

    def add(freq, start, length, amp, attack, decay=None, harm=((1, 1.0),)):
        """Нота из гармоник (отношение частоты, громкость[, во сколько раз быстрее затухает])."""
        i0 = int(start * sr)
        cnt = min(int(length * sr), n - i0)
        for i in range(cnt):
            t = i / sr
            a_env = min(1.0, t / attack)
            if decay is None:  # ровная нота: нарастает и уходит
                env = a_env * min(1.0, (length - t) / (length * .45))
                if env <= 0:
                    continue
                v = sum(a * math.sin(2 * math.pi * freq * h * t) for h, a, *_ in harm) * env
            else:  # удар: быстро звучит и затухает, верхние гармоники затухают быстрее
                v = a_env * sum(a * math.exp(-t * decay * (dm[0] if dm else 1.0)) * math.sin(2 * math.pi * freq * h * t)
                                for h, a, *dm in harm)
            buf[i0 + i] += v * amp

    echo = ((0.19, .32), (0.39, .18))
    if kind == "ember":    # тёплый нарастающий аккорд со звонкими нотами
        add(110.0, 0.0, 3.5, .16, 1.0, harm=((1, 1.0), (2, .25)))
        add(164.81, 0.15, 3.3, .10, 1.0, harm=((1, 1.0), (2, .2)))
        for f, st, a in ((220.0, 0.30, .20), (329.63, 0.62, .17), (440.0, 0.95, .16), (554.37, 1.32, .12)):
            add(f, st, 1.7, a, 0.012, decay=2.6, harm=((1, 1.0), (2, .35), (3, .12)))
    elif kind == "bell":   # колокол: неточные обертоны, три удара
        bell = ((0.5, .5, .6), (1, 1.0, 1.0), (1.2, .6, 1.4), (1.5, .35, 1.8), (2.0, .4, 2.2), (2.5, .2, 3.0),
                (4.0, .12, 4.0))
        for f, st, a in ((196.0, 0.0, .30), (293.66, 1.05, .22), (392.0, 1.9, .16)):
            add(f, st, 3.0, a, 0.004, decay=1.1, harm=bell)
        echo = ((0.27, .30), (0.55, .16))
    elif kind == "crystal":  # быстрые высокие звоночки
        for i, f in enumerate((659.26, 830.61, 987.77, 1318.51, 1661.22)):
            add(f, 0.16 * i, 1.5, .17 - .01 * i, 0.004, decay=3.2, harm=((1, 1.0), (2, .15), (3.01, .08)))
        echo = ((0.23, .40), (0.46, .25), (0.70, .14))
    elif kind == "gong":   # низкий гонг с долгим затуханием
        gong = ((1, 1.0, .5), (1.47, .7, .8), (2.09, .55, 1.0), (2.62, .4, 1.3), (3.0, .3, 1.6), (4.18, .2, 2.2))
        add(98.0, 0.0, 4.0, .24, 0.03, decay=.9, harm=gong)
        add(49.0, 0.0, 4.0, .16, 0.20, decay=.7, harm=((1, 1.0),))
        echo = ((0.31, .26), (0.62, .14))
    else:                  # «пламя»: шум нарастает, трещат искры
        rnd = random.Random(5)
        y = 0.0
        for i in range(n):
            t = i / sr
            y += .07 * (rnd.uniform(-1, 1) - y)
            env = min(1.0, t / 1.2) ** 1.5 * min(1.0, (dur - t) / 1.4)
            buf[i] = y * 3.0 * max(0.0, env)
        for _ in range(46):
            st = rnd.uniform(.3, dur - 1.0)
            i0 = int(st * sr)
            amp = rnd.uniform(.15, .5)
            for j in range(int(.012 * sr)):
                if i0 + j < n:
                    buf[i0 + j] += rnd.uniform(-1, 1) * amp * math.exp(-j / (.003 * sr))
        echo = ()
    out = buf[:]
    for delay, gain in echo:
        d = int(delay * sr)
        for i in range(d, n):
            out[i] += buf[i - d] * gain
    mags = sorted(abs(v) for v in out)
    ref = max(1e-9, mags[int(len(mags) * .999)])
    k = 0.55 / ref
    fade = int(0.35 * sr)
    from array import array
    tanh = math.tanh
    pcm = array("h", (int(tanh(v * k * (1.0 if i < n - fade else (n - i) / fade)) * 32000)
                      for i, v in enumerate(out)))
    if sys.byteorder == "big":
        pcm.byteswap()
    bio = io.BytesIO()
    with wave.open(bio, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    return bio.getvalue()


def scale_wav(wav, gain):
    """Тот же звук, но тише: множим каждый отсчёт (16 бит) на gain."""
    import io
    import wave
    from array import array
    with wave.open(io.BytesIO(wav), "rb") as r:
        ch, sw, sr, frames = r.getnchannels(), r.getsampwidth(), r.getframerate(), r.readframes(r.getnframes())
    if sw != 2:
        return wav
    pcm = array("h")
    pcm.frombytes(frames)
    if sys.byteorder == "big":
        pcm.byteswap()
    pcm = array("h", (int(v * gain) for v in pcm))
    if sys.byteorder == "big":
        pcm.byteswap()
    bio = io.BytesIO()
    with wave.open(bio, "wb") as w:
        w.setnchannels(ch)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    return bio.getvalue()


def volume_gain(volume):
    """Ползунок 0..100 -> множитель громкости (квадрат: на слух ползунок идёт ровнее)."""
    try:
        v = max(0, min(100, int(volume)))
    except (TypeError, ValueError):
        v = 100
    return (v / 100.0) ** 2


def load_welcome(kind, volume=100):
    """Звук приветствия с учётом громкости (100 = как был)."""
    wav = _load_welcome_base(kind)
    gain = volume_gain(volume)
    if gain >= 0.999:
        return wav
    key = (kind, round(gain, 4))
    out = _WELCOME_SCALED.get(key)
    if out is None:
        out = scale_wav(wav, gain)
        if len(_WELCOME_SCALED) > 40:
            _WELCOME_SCALED.clear()
        _WELCOME_SCALED[key] = out
    return out


def _load_welcome_base(kind):
    """Готовый звук: из памяти, из кэша на диске (мгновенно) или считается один раз и кладётся в кэш."""
    wav = _WELCOME.get(kind)
    if wav:
        return wav
    f = ROOT / f"welcome_{kind}_r{WELCOME_REV}.wav"
    try:
        wav = f.read_bytes()
        if len(wav) < 4000:
            raise ValueError("битый кэш")
    except Exception:
        wav = make_welcome_wav(kind)
        try:
            ROOT.mkdir(parents=True, exist_ok=True)
            f.write_bytes(wav)
        except Exception:
            pass
    _WELCOME[kind] = wav
    return wav


def play_welcome(kind, purge=False, volume=100):
    """Проигрывает звук приветствия (вызывать из фонового потока: звук играется до конца)."""
    if sys.platform != "win32":
        return
    import winsound
    if purge:
        winsound.PlaySound(None, winsound.SND_PURGE)
    if kind not in SOUND_KEYS or kind == "off" or volume_gain(volume) <= 0:
        return
    wav = load_welcome(kind, volume)
    try:  # winsound не умеет играть из памяти асинхронно, поэтому играем в фоновом потоке
        winsound.PlaySound(wav, winsound.SND_MEMORY)
    except Exception:
        ROOT.mkdir(parents=True, exist_ok=True)
        f = ROOT / "welcome.wav"
        f.write_bytes(wav)
        winsound.PlaySound(str(f), winsound.SND_FILENAME)


_WELCOME = {}
_WELCOME_SCALED = {}

MUSIC_FILE = "ember_music.mp3"


def find_music():
    """Файл мелодии: рядом с лаунчером (или с .exe), внутри сборки PyInstaller или в папке данных лаунчера."""
    dirs = []
    try:
        if getattr(sys, "frozen", False):
            if getattr(sys, "_MEIPASS", None):
                dirs.append(Path(sys._MEIPASS))
            dirs.append(Path(sys.executable).resolve().parent)
        dirs.append(Path(__file__).resolve().parent)
    except Exception:
        pass
    dirs += [ROOT, ROOT / "music", Path.cwd()]
    for d in dirs:
        try:
            p = d / MUSIC_FILE
            if p.is_file():
                return p
            for p in sorted(d.glob("Valley_of_Dreams*.mp3")):  # под исходным именем файла тоже найдём
                return p
        except Exception:
            continue
    return None


class MusicPlayer:
    """Фоновая мелодия через встроенный в Windows MCI: mp3 играет без сторонних библиотек. Все команды идут из
    одного фонового потока, поэтому большой файл не подвешивает окно, а мелодия сама начинается заново."""
    ALIAS = "ember_bgm"

    def __init__(self):
        self.q = queue.Queue()
        self.thread = None

    @staticmethod
    def mci_volume(v):
        return int(round(1000 * volume_gain(v)))

    def _alive(self):
        return self.thread is not None and self.thread.is_alive()

    def _run(self):
        import ctypes
        mci = ctypes.windll.winmm.mciSendStringW
        buf = ctypes.create_unicode_buffer(128)
        al = self.ALIAS

        def cmd(text):
            err = mci(text, buf, 127, 0)
            return err, buf.value

        def close():
            cmd(f"stop {al}")
            cmd(f"close {al}")
        opened, path = False, None
        while True:
            try:
                item = self.q.get(timeout=1.0)
            except queue.Empty:
                item = None
            try:
                if item is None:  # раз в секунду: если мелодия закончилась, пускаем заново
                    if opened:
                        err, mode = cmd(f"status {al} mode")
                        if not err and mode == "stopped":
                            cmd(f"play {al} from 0")
                    continue
                op = item[0]
                if op == "quit":
                    if opened:
                        close()
                    return
                if op == "vol":
                    if opened:
                        cmd(f"setaudio {al} volume to {self.mci_volume(item[1])}")
                elif op == "stop":
                    if opened:
                        close()
                        opened = False
                elif op == "play":
                    new_path, vol = item[1], item[2]
                    if opened and new_path == path:
                        cmd(f"setaudio {al} volume to {self.mci_volume(vol)}")
                        err, mode = cmd(f"status {al} mode")
                        if mode != "playing":
                            cmd(f"play {al} from 0")
                        continue
                    if opened:
                        close()
                        opened = False
                    err, _ = cmd(f'open "{new_path}" type mpegvideo alias {al}')
                    if err:
                        err, _ = cmd(f'open "{new_path}" alias {al}')
                    if err:
                        write_log(f"music: не удалось открыть {new_path} (MCI error {err})")
                        continue
                    opened, path = True, new_path
                    cmd(f"setaudio {al} volume to {self.mci_volume(vol)}")
                    cmd(f"play {al} from 0")
            except Exception:
                write_log("music\n" + traceback.format_exc())

    def play(self, path, vol):
        if sys.platform != "win32":
            return
        if not self._alive():
            self.thread = threading.Thread(target=self._run, daemon=True)
            self.thread.start()
        self.q.put(("play", str(path), int(vol)))

    def set_volume(self, vol):
        if self._alive():
            self.q.put(("vol", int(vol)))

    def stop(self):
        if self._alive():
            self.q.put(("stop",))


MUSIC = MusicPlayer()


DLG_BG, DLG_BAR, DLG_FG = "#0b0808", "#000000", "#ffffff"


def _dlg_icon(c, kind):
    if kind == "error":
        c.create_oval(3, 3, 37, 37, fill="#d62828", outline="")
        c.create_line(13, 13, 27, 27, fill="#ffffff", width=4, capstyle="round")
        c.create_line(27, 13, 13, 27, fill="#ffffff", width=4, capstyle="round")
    elif kind == "warning":
        c.create_polygon(20, 3, 38, 35, 2, 35, fill="#f2b01e", outline="", joinstyle="round")
        c.create_rectangle(18.5, 14, 21.5, 26, fill="#000000", outline="")
        c.create_oval(18.3, 28, 21.7, 31.4, fill="#000000", outline="")
    else:
        c.create_oval(3, 3, 37, 37, fill="#2f7fd6" if kind == "info" else "#a31515", outline="")
        c.create_text(20, 20, text="i" if kind == "info" else "?", fill="#ffffff", font=(FONT, 17, "bold"))


def _dialog(kind, title, message, buttons, default, cancel):
    """Своё окно сообщения: чёрный фон, белый текст, красная главная кнопка."""
    root = tk._default_root
    if root is None:
        return cancel
    res = {"v": cancel}
    d = tk.Toplevel(root)
    d.withdraw()
    d.title(title or "Ember Launcher")
    d.configure(bg=DLG_BG)
    d.resizable(False, False)
    try:
        d.transient(root)
        ico = getattr(root, "_icon", None)
        if ico is not None:
            d.iconphoto(False, ico)
    except Exception:
        pass

    def done(v):
        res["v"] = v
        d.destroy()

    body = tk.Frame(d, bg=DLG_BG)
    body.pack(fill="both", expand=True, padx=28, pady=(26, 20))
    ic = tk.Canvas(body, width=40, height=40, bg=DLG_BG, highlightthickness=0)
    ic.pack(side="left", anchor="n", padx=(0, 16))
    _dlg_icon(ic, kind)
    tk.Label(body, text=message, bg=DLG_BG, fg=DLG_FG, font=(FONT, 10), justify="left", anchor="w",
             wraplength=380).pack(side="left", anchor="n")
    bar = tk.Frame(d, bg=DLG_BAR)
    bar.pack(fill="x")
    first = None
    for i, (label, val) in reversed(list(enumerate(buttons))):
        main = i == default
        bg, hv = ("#a31515", "#c21f1f") if main else ("#1c1414", "#2c1e1e")
        b = tk.Button(bar, text=label, bg=bg, fg=DLG_FG, activebackground=hv, activeforeground=DLG_FG,
                      relief="flat", bd=0, highlightthickness=0, padx=26, pady=7, cursor="hand2",
                      font=(FONT, 9, "bold"), command=lambda v=val: done(v))
        b.bind("<Enter>", lambda e, b=b, hv=hv: b.configure(bg=hv))
        b.bind("<Leave>", lambda e, b=b, bg=bg: b.configure(bg=bg))
        b.pack(side="right", padx=(0, 12), pady=12)
        if main:
            first = b
    d.bind("<Return>", lambda e: done(buttons[default][1]))
    d.bind("<Escape>", lambda e: done(cancel))
    d.protocol("WM_DELETE_WINDOW", lambda: done(cancel))
    d.update_idletasks()
    w, h = d.winfo_reqwidth(), d.winfo_reqheight()
    try:
        if root.winfo_viewable() and root.winfo_width() > 100:
            x = root.winfo_rootx() + (root.winfo_width() - w) // 2
            y = root.winfo_rooty() + (root.winfo_height() - h) // 2
        else:
            raise ValueError
    except Exception:
        x, y = (d.winfo_screenwidth() - w) // 2, (d.winfo_screenheight() - h) // 2
    d.geometry(f"+{max(0, x)}+{max(0, y)}")
    dark_titlebar(d)
    d.deiconify()
    try:
        d.wait_visibility()
        d.grab_set()
    except Exception:
        pass
    d.focus_force()
    if first is not None:
        first.focus_set()
    root.wait_window(d)
    return res["v"]


def _make_msg(kind, buttons, default, cancel):
    def fn(title=None, message=None, *a, **kw):
        return _dialog(kind, tr(title), tr(message), [(tr(lb), v) for lb, v in buttons], default, cancel)
    return fn


messagebox.showerror = _make_msg("error", [("ОК", "ok")], 0, "ok")
messagebox.showinfo = _make_msg("info", [("ОК", "ok")], 0, "ok")
messagebox.showwarning = _make_msg("warning", [("ОК", "ok")], 0, "ok")
messagebox.askyesno = _make_msg("question", [("Да", True), ("Нет", False)], 0, False)
messagebox.askokcancel = _make_msg("question", [("ОК", True), ("Отмена", False)], 0, False)
_ask_open = filedialog.askopenfilename


def _askopen(*a, **kw):
    if "title" in kw:
        kw["title"] = tr(kw["title"])
    if kw.get("filetypes"):
        kw["filetypes"] = [(tr(n), pat) for n, pat in kw["filetypes"]]
    return _ask_open(*a, **kw)


filedialog.askopenfilename = _askopen


# размеры: окно фиксированное, чтобы фон считался один раз
BW, BH, SIDE = 736, 480, 84
TOPH, NTW = 56, 72   # новый интерфейс: высота верхней панели и ширина её кнопки
UI = {"t": 0.0}   # 0 — прежний интерфейс, 1 — новый; между ними идёт плавный переход
NAVH, LOGOH = 48, 66  # 8 пунктов меню: 66 + 8*48 + 30 = 480
# полупрозрачные панели на каждой странице (координаты чётные)
SUPPORT_TG = "https://t.me/EmberLauncherHelp"
CHANNEL_TG = "https://t.me/ember_launcher"
DISCORD_URL = "https://discord.gg/vvp2gCQN6"


PANELS = {
    "play": [(32, 100, 704, 232), (32, 240, 704, 452)],
    "lang": [(32, 100, 704, 452)],
    "mods": [(32, 100, 704, 392)],
    "mr": [(32, 100, 704, 436)],
    "bedrock": [(32, 100, 704, 436)],
    "settings": [(32, 100, 704, 436)],
    "look": [(32, 100, 704, 436)],
    "support": [(32, 100, 704, 436)],
    "account": [(32, 100, 704, 436)],
    "opt": [(32, 100, 704, 436)],
}


# ───────────────────────── Java: свой выбор (Adoptium Temurin и другие) ─────────────────────────
JAVA_MODES = [("auto", "Авто (Java от Mojang)"),
              ("temurin", "Adoptium Temurin · под версию игры"),
              ("temurin8", "Adoptium Temurin 8"), ("temurin17", "Adoptium Temurin 17"),
              ("temurin21", "Adoptium Temurin 21"), ("temurin25", "Adoptium Temurin 25"),
              ("system", "Java из системы"), ("custom", "Свой файл java…")]
JAVA_KEYS = [k for k, _ in JAVA_MODES]
JVM_PRESETS = [("none", "Без дополнительных флагов"),
               ("aikar", "Aikar · G1GC (меньше подвисаний)"),
               ("serial", "Мало памяти · SerialGC (слабые ПК)")]
JVM_PRESET_FLAGS = {
    "none": [],
    "aikar": ["-XX:+UnlockExperimentalVMOptions", "-XX:+UseG1GC", "-XX:+ParallelRefProcEnabled",
              "-XX:MaxGCPauseMillis=200", "-XX:+DisableExplicitGC", "-XX:G1NewSizePercent=30",
              "-XX:G1MaxNewSizePercent=40", "-XX:G1HeapRegionSize=8M", "-XX:G1ReservePercent=20",
              "-XX:G1HeapWastePercent=5", "-XX:G1MixedGCCountTarget=4",
              "-XX:InitiatingHeapOccupancyPercent=15", "-XX:G1MixedGCLiveThresholdPercent=90",
              "-XX:G1RSetUpdatingPauseTimePercent=5", "-XX:SurvivorRatio=32", "-XX:+PerfDisableSharedMem",
              "-XX:MaxTenuringThreshold=1"],
    "serial": ["-XX:+UseSerialGC"],
}
TEMURIN_LTS = (8, 11, 17, 21, 25)
TEMURIN_URL = "https://api.adoptium.net/v3/binary/latest/{major}/ga/{os}/{arch}/jre/hotspot/normal/eclipse"


def lts_for(need):
    """Наименьшая Java Temurin (LTS), которая не старше нужной версии."""
    return next((m for m in TEMURIN_LTS if m >= (need or 8)), TEMURIN_LTS[-1])


def major_guess(ver):
    """Какая Java нужна версии игры, если её json ещё не скачан."""
    k = tuple(int(x) for x in re.findall(r"\d+", ver)[:3]) or (1, 0)
    if k[0] >= 26:
        return 25
    if k >= (1, 20, 5):
        return 21
    return 17 if k >= (1, 17) else 8


def load_cfg():
    try:
        saved = json.loads(CFG_FILE.read_text(encoding="utf-8"))
        cfg = {**DEFAULTS, **saved}
        if "loader" not in saved:  # старый конфиг: галочка Fabric превращается в загрузчик
            cfg["loader"] = "fabric" if saved.get("fabric", True) else "vanilla"
    except Exception:
        cfg = dict(DEFAULTS)
    if not isinstance(cfg.get("ely"), dict):
        cfg["ely"] = {}
    accs = cfg.get("accounts")
    accs = [a for a in accs if isinstance(a, dict) and a.get("id") and a.get("name")
            and a.get("type") in ("offline", "ely")] if isinstance(accs, list) else []
    if not accs:  # переносим старые настройки (ник и вход Ely.by) в список аккаунтов
        accs = [{"id": uuid.uuid4().hex[:8], "type": "offline", "name": str(cfg.get("nick") or "Player")}]
        ely = cfg.get("ely") or {}
        active = accs[0]["id"]
        if ely.get("name"):
            accs.append({"id": uuid.uuid4().hex[:8], "type": "ely", "name": ely["name"],
                         "uuid": ely.get("uuid", ""), "accessToken": ely.get("accessToken", "")})
            if cfg.get("mode") == "ely":
                active = accs[-1]["id"]
        cfg["active"] = active
    cfg["accounts"] = accs
    if cfg.get("active") not in [a["id"] for a in accs]:
        cfg["active"] = accs[0]["id"]
    if cfg.get("loader") not in [k for k, _ in LOADERS]:
        cfg["loader"] = "fabric" if cfg.get("fabric", True) else "vanilla"
    if cfg.get("mods_active") not in ("fabric", "forge", "neoforge", "none"):
        cfg["mods_active"] = "fabric"
    if not isinstance(cfg.get("opt_mods"), dict):
        cfg["opt_mods"] = {}
    if not isinstance(cfg.get("opt_deps"), list):
        cfg["opt_deps"] = []
    if not isinstance(cfg.get("mr_mods"), dict):
        cfg["mr_mods"] = {}
    if cfg.get("theme") not in THEMES:
        cfg["theme"] = "default"
    if cfg.get("bg") not in [k for k, _ in BACKGROUNDS]:
        cfg["bg"] = "claws"
    try:
        cfg["bg_dim"] = max(0, min(80, int(cfg.get("bg_dim", 45))))
    except (TypeError, ValueError):
        cfg["bg_dim"] = 45
    cfg["bg_custom"] = str(cfg.get("bg_custom") or "")
    cfg["show_all"] = bool(cfg.get("show_all"))
    cfg["new_ui"] = bool(cfg.get("new_ui"))   # новый интерфейс: по умолчанию выключен
    cfg["new_menu"] = bool(cfg.get("new_menu"))   # новое стартовое меню: по умолчанию выключено
    cfg["ely_skins"] = bool(cfg.get("ely_skins", True))
    cfg["java_mode"] = cfg.get("java_mode") if cfg.get("java_mode") in JAVA_KEYS else "auto"
    cfg["java_custom"] = str(cfg.get("java_custom") or "")
    cfg["jvm_preset"] = cfg.get("jvm_preset") if cfg.get("jvm_preset") in JVM_PRESET_FLAGS else "none"
    cfg["java_console"] = bool(cfg.get("java_console"))
    cfg["guide_seen"] = bool(cfg.get("guide_seen"))
    cfg["seen_version"] = str(cfg.get("seen_version") or "")
    ws = cfg.get("welcome_sound", "ember")
    cfg["welcome_sound"] = "ember" if ws is True else "off" if ws is False else (ws if ws in SOUND_KEYS else "ember")
    cfg["music_on"] = bool(cfg.get("music_on", True))   # мелодия в лаунчере: по умолчанию включена
    for _k, _d in (("music_vol", 50), ("welcome_vol", 100)):
        try:
            cfg[_k] = max(0, min(100, int(cfg.get(_k, _d))))
        except (TypeError, ValueError):
            cfg[_k] = _d
    if cfg.get("lang") not in dict(LANGS):
        cfg["lang"] = "ru"
    return cfg


def save_cfg(cfg):
    ROOT.mkdir(parents=True, exist_ok=True)
    CFG_FILE.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


def write_log(text):
    try:
        ROOT.mkdir(parents=True, exist_ok=True)
        with LOG_FILE.open("a", encoding="utf-8") as f:
            f.write(text + "\n" + "-" * 60 + "\n")
    except Exception:
        pass


def open_path(path):
    path = str(path)
    if sys.platform.startswith("win"):
        os.startfile(path)  # noqa
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


# ───────────────────────── Bedrock (только запуск уже установленной игры) ─────────────────────────
BEDROCK_EXTS = ("*.mcpack", "*.mcaddon", "*.mcworld", "*.mctemplate")
BEDROCK_STORE_URL = "https://www.minecraft.net/ru-ru/download"


def bedrock_data_dirs():
    """Возможные папки данных Bedrock (com.mojang) в Windows: новая версия (GDK) и старая (UWP)."""
    out = []
    if sys.platform.startswith("win"):
        appdata, local = os.environ.get("APPDATA"), os.environ.get("LOCALAPPDATA")
        if appdata:
            out.append(Path(appdata) / "Minecraft Bedrock" / "Users" / "Shared" / "games" / "com.mojang")
        if local:
            out.append(Path(local) / "Packages" / "Microsoft.MinecraftUWP_8wekyb3d8bbwe"
                       / "LocalState" / "games" / "com.mojang")
    return out


def bedrock_dir():
    for d in bedrock_data_dirs():
        if d.exists():
            return d
    return None


def bedrock_installed():
    """Игра считается установленной, если у неё есть папка данных. Сами файлы игры лаунчер не трогает."""
    if bedrock_dir() is not None:
        return True
    local = os.environ.get("LOCALAPPDATA")
    return bool(local) and (Path(local) / "Packages" / "Microsoft.MinecraftUWP_8wekyb3d8bbwe").exists()


# ───────────────────────── Ely.by ─────────────────────────
def ely_request(path, payload):
    r = requests.post(ELY_AUTH + path, json=payload, timeout=20)
    try:
        data = r.json()
    except ValueError:
        data = {}
    if r.status_code >= 400:
        msg = data.get("errorMessage") or data.get("error") or f"HTTP {r.status_code}"
        low = msg.lower()
        if "two factor" in low or "two-factor" in low:
            msg = "Включена двухфакторная защита: введи пароль и код через двоеточие (пароль:123456)"
        elif "credentials" in low:
            msg = "Неверный ник/e-mail или пароль"
        raise RuntimeError(msg)
    return data


def ensure_authlib(status):
    """authlib-injector: программа, которая подключает игру к Ely.by (скины)."""
    if AUTHLIB_JAR.is_file() and AUTHLIB_JAR.stat().st_size > 10000:
        return str(AUTHLIB_JAR)
    status("Скачиваю authlib-injector…")
    url, sha = None, None
    try:
        info = requests.get(AUTHLIB_LATEST, timeout=20).json()
        url = info["download_url"]
        sha = (info.get("checksums") or {}).get("sha256")
    except Exception:
        rel = requests.get(AUTHLIB_GITHUB, timeout=20).json()
        for a in rel.get("assets", []):
            if a.get("name", "").endswith(".jar"):
                url = a["browser_download_url"]
                break
    if not url:
        raise RuntimeError("Не удалось найти authlib-injector")
    data = requests.get(url, timeout=90).content
    if sha and hashlib.sha256(data).hexdigest() != sha:
        raise RuntimeError("authlib-injector скачался с ошибкой (контрольная сумма не совпала)")
    ROOT.mkdir(parents=True, exist_ok=True)
    AUTHLIB_JAR.write_bytes(data)
    return str(AUTHLIB_JAR)


def temurin_dir(major):
    return ROOT / "java" / f"temurin-{major}"


def temurin_exe(major):
    """Путь к скачанной Java Temurin (javaw.exe в Windows) или None."""
    d = temurin_dir(major)
    if not d.is_dir():
        return None
    name = "javaw.exe" if sys.platform == "win32" else "java"
    for p in d.rglob(name):
        if p.parent.name == "bin" and p.is_file():
            return str(p)
    return None


def ensure_temurin(major, status):
    """Скачивает Java Temurin с Adoptium (если её ещё нет) и возвращает путь к ней."""
    exe = temurin_exe(major)
    if exe:
        return exe
    osn = {"win32": "windows", "darwin": "mac"}.get(sys.platform, "linux")
    arch = "aarch64" if platform.machine().lower() in ("arm64", "aarch64") else "x64"
    url = TEMURIN_URL.format(major=major, os=osn, arch=arch)
    d = temurin_dir(major)
    d.parent.mkdir(parents=True, exist_ok=True)
    tmp = d.parent / f"temurin-{major}.download"
    shutil.rmtree(d, ignore_errors=True)
    try:
        with requests.get(url, stream=True, timeout=30) as r:
            r.raise_for_status()
            total, got, last = int(r.headers.get("content-length") or 0), 0, 0.0
            with tmp.open("wb") as f:
                for chunk in r.iter_content(262144):
                    f.write(chunk)
                    got += len(chunk)
                    if total and time.time() - last > 0.3:
                        last = time.time()
                        status(f"Скачиваю Java Temurin {major}… {got * 100 // total}%")
        status(f"Распаковываю Java Temurin {major}…")
        d.mkdir(parents=True, exist_ok=True)
        if zipfile.is_zipfile(tmp):
            with zipfile.ZipFile(tmp) as z:
                z.extractall(d)
        else:
            with tarfile.open(tmp) as t:
                try:
                    t.extractall(d, filter="data")
                except TypeError:
                    t.extractall(d)
    except Exception:
        shutil.rmtree(d, ignore_errors=True)
        raise
    finally:
        try:
            tmp.unlink()
        except OSError:
            pass
    exe = temurin_exe(major)
    if not exe:
        shutil.rmtree(d, ignore_errors=True)
        raise RuntimeError(f"Java Temurin {major} скачалась, но запускающий файл не найден.")
    if sys.platform != "win32":
        os.chmod(exe, 0o755)
    return exe


# Официальные патчи Authlib от Ely.by (те же, что ставит Legacy Launcher): игра берёт скины по нику
# из системы скинов Ely.by (она заодно отдаёт скины лицензионных игроков), поэтому скины видны
# и на серверах в офлайн-режиме. Одного authlib-injector для этого мало.
# версия authlib в игре -> (версия патча, sha1)
ELY_AUTHLIB = {
    "7.0.61": ("7.0.61-ely.1", "af1191a79834f44dcc582291b7325954878047f7"),
    "7.0.60": ("7.0.60-ely.1", "3e8352ab60ca4704ff6fb0af736a9a431d4e6ee3"),
    "6.0.59": ("6.0.59-ely.1", "94da02aceeddc745c423d404415ef1e9c25d3548"),
    "6.0.58": ("6.0.58-ely.2", "e73f226c7fa9375717b9b8f56d8208748302d7ab"),
    "6.0.57": ("6.0.57-ely.5", "ad3a928338763c0e842c2bd0c5d4191a33d27927"),
    "6.0.55": ("6.0.55-ely.5", "ef7160542c3ee96f15612d5931f9bd864c7a2de8"),
    "6.0.54": ("6.0.54-ely.5", "61580096b97deb5a4cc43eb301f9d67d2936b12f"),
    "6.0.52": ("6.0.52-ely.5", "53b9f8dc083443b4de38509385857f02212c72d0"),
    "5.0.51": ("5.0.51-ely.5", "b426f5db0231f56034769036c1a0c833d5c02a88"),
    "5.0.50": ("5.0.50-ely.5", "2f164445046606f59948ad93a5992f621da14658"),
    "5.0.47": ("5.0.47-ely.5", "6dd706690076a0a2c7b15137345d5d3c3c27cabb"),
    "5.0.46": ("5.0.46-ely.5", "5a6043811ba4276b814644225b31f3a656f7af6f"),
    "4.0.43": ("4.0.43-ely.5", "093350f132b56ec411c53485047810f27c00d4f2"),
    "3.18.38": ("3.18.38-ely.6", "8ad1adc0df55aa40397b4fe737bf29ab9492a6b5"),
    "3.16.29": ("3.16.29-ely.6", "8c232167ad101526c6f5a3bda780bea39140d2d2"),
    "3.11.50": ("3.11.50-ely.6", "10675495be715997a27c0043aa529d9f5a1f684f"),
    "3.11.49": ("3.11.49-ely.6", "13160d1e5ecacfac051cc809ce6e801397afe92d"),
    "3.5.41": ("3.5.41-ely.6", "91b6a094f86c1269436c47d214fb2d6bdef879fb"),
    "3.3.39": ("3.3.39-ely.5", "b843b9add40eaa641d3fd80643918d2b79f7d780"),
    "3.2.38": ("3.2.38-ely.4", "fab7e8e424152c25d741429dad6b41dc4175a9ba"),
    "2.3.31": ("2.3.31-ely.5", "ed40d138ad7441669c058c0949c8a5b63adc223d"),
    "2.1.28": ("2.1.28-ely.5", "daed558eb4b27d0a62d201ea657b0862d9484bc1"),
    "1.6.25": ("1.6.25-ely.4", "78ebba98fc56ead2f9f308cdf3d296afeb0b3944"),
    "1.5.25": ("1.5.25-ely.4", "e484a7411b06d17e904b4f6f65ed24b19ea93a93"),
    "1.5.24": ("1.5.24-ely.4", "d0486ae1433149b88aa3a97ef56f81abba668b7e"),
    "1.5.22": ("1.5.22-ely.4", "e6850fca7fccd441d6d8085df67cc96ff1338c81"),
    "1.5.21": ("1.5.21-ely.4", "0371caf8776f5010960a1eb1142616af7aa350ab"),
    "1.5.13": ("1.5.13-ely.5", "dda94e6bfa634b92834e7d4ffe10beddf4be6e1f"),
    "1.5.12": ("1.5.12-ely.5", "0f7edad2772bdc19b2ab4b3971b830116a51b4b1"),
    "1.5.8": ("1.5.8-ely.5", "06a99d28d4b938693c81ee15c41697a73668a832"),
    "1.5.6": ("1.5.6-ely.5", "e39efb0c2bd5683e0730307b3148ad02f1d9057f"),
    "1.3.1": ("1.3.1-ely.1", "d320de4a2d0c1c2fa71101403663a6d16b0c1c90"),
    "1.3": ("1.3-ely.1", "133ddff9eccf261189407ef8d8bf5b295773e16d"),
    "1.2": ("1.2-ely.1", "d12eedcbb2673bd027335900741b149cdfea9a11"),
}
ELY_AUTHLIB_REPO = "https://llaun.ch/repo/libraries/by/ely/authlib/{0}/authlib-{0}.jar"
ELY_AUTHLIB_META = "https://raw.githubusercontent.com/ElyPrismLauncher/Launcher/develop/epl_metadata.json"


def game_authlib_version(ver):
    """Версия Authlib, которую использует эта версия игры (смотрим список библиотек в её json)."""
    vid = ver
    for _ in range(4):
        try:
            data = json.loads((GAME_DIR / "versions" / vid / f"{vid}.json").read_text(encoding="utf-8"))
        except Exception:
            return None
        for lib in data.get("libraries", []):
            m = re.match(r"com\.mojang:authlib:([^:]+)$", lib.get("name", ""))
            if m:
                return m.group(1)
        vid = data.get("inheritsFrom")
        if not vid:
            return None
    return None


def ely_authlib_table():
    """Таблица патчей: свежая с GitHub (там появляются новые версии игры), иначе встроенная."""
    table = {k: (n, sha, ELY_AUTHLIB_REPO.format(n)) for k, (n, sha) in ELY_AUTHLIB.items()}
    try:
        r = requests.get(ELY_AUTHLIB_META, timeout=8)
        r.raise_for_status()
        for k, e in r.json().get("overrides", {}).get("com.mojang:authlib", {}).items():
            m = re.match(r"by\.ely:authlib:(.+)$", e.get("name", ""))
            if m and e.get("url") and e.get("sha1"):
                table[k] = (m.group(1), e["sha1"], e["url"])
    except Exception:
        write_log("ely authlib meta: " + traceback.format_exc().splitlines()[-1])
    return table


def ensure_ely_authlib(ver, status):
    """(версия игровой Authlib, путь к патчу Ely.by) или None, если для этой версии патча нет."""
    base = game_authlib_version(ver)
    if not base:
        return None
    entry = ely_authlib_table().get(base)
    if not entry:
        write_log(f"патча Ely.by для authlib {base} нет")
        return None
    name, sha1, url = entry
    dest = GAME_DIR / "libraries" / "by" / "ely" / "authlib" / name / f"authlib-{name}.jar"
    if not (dest.is_file() and hashlib.sha1(dest.read_bytes()).hexdigest().lower() == sha1.lower()):
        status("Скачиваю патч Ely.by для скинов…")
        data = requests.get(url, timeout=40).content
        if hashlib.sha1(data).hexdigest().lower() != sha1.lower():
            raise RuntimeError("патч Ely.by скачался с ошибкой (контрольная сумма не совпала)")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
    return base, str(dest)


def swap_authlib(cmd, base, new_path):
    """Подменяет в командной строке игры Authlib на патч Ely.by (и в -cp, и в -DlegacyClassPath у Forge)."""
    pat = re.compile(r"(^|=)([^=]*authlib[\\/]" + re.escape(base) + r"[\\/]authlib-" + re.escape(base) + r"\.jar)$")
    n = 0
    for i, arg in enumerate(cmd):
        if f"authlib-{base}.jar" not in arg:
            continue
        parts = arg.split(os.pathsep)
        for j, part in enumerate(parts):
            m = pat.search(part)
            if m:
                parts[j] = part[:m.start(2)] + new_path
                n += 1
        cmd[i] = os.pathsep.join(parts)
    return n


# ───────────────────────── фон: когти, градиенты, звёзды, свои картинки ─────────────────────────
BG_LOCK = threading.Lock()
_CLAW_CACHE = {}


def _blur_axis(rows, r):
    out = []
    for row in rows:
        n = len(row)
        pre = [0.0]
        pre.extend(accumulate(row))
        out.append([(pre[min(i + r + 1, n)] - pre[max(i - r, 0)]) /
                    (min(i + r + 1, n) - max(i - r, 0)) for i in range(n)])
    return out


def _blur(grid, r, passes):
    for _ in range(passes):
        grid = _blur_axis(grid, r)
        grid = [list(c) for c in zip(*grid)]
        grid = _blur_axis(grid, r)
        grid = [list(c) for c in zip(*grid)]
    return grid


def _cluster(s0, e0, bend, gap, rmax, offs):
    dx, dy = e0[0] - s0[0], e0[1] - s0[1]
    ln = math.hypot(dx, dy)
    nx, ny = -dy / ln, dx / ln
    out = []
    for o, t0, t1 in offs:
        s = (s0[0] + nx * gap * o, s0[1] + ny * gap * o)
        e = (e0[0] + nx * gap * o, e0[1] + ny * gap * o)
        c = ((s[0] + e[0]) / 2 + nx * bend, (s[1] + e[1]) / 2 + ny * bend)
        out.append((s, c, e, rmax, t0, t1))
    return out


def claw_fields():
    """Тяжёлая часть: маски свечения и сердцевины когтей. Считается один раз, цвета подбираются под тему отдельно."""
    if "f" in _CLAW_CACHE:
        return _CLAW_CACHE["f"]
    w2, h2 = BW // 2, BH // 2
    mask = [[0.0] * w2 for _ in range(h2)]
    slashes = (_cluster((318, -30), (176, 262), 34, 27, 3.6, [(-1, 0.04, 0.86), (0, 0.0, 1.0), (1, 0.1, 0.8)])
               + _cluster((120, 150), (20, 290), -16, 17, 2.5, [(-1, 0.0, 0.9), (0, 0.05, 1.0), (1, 0.1, 0.75)]))
    for s, c, e, rmax, t0, t1 in slashes:
        n = 260
        for k in range(n + 1):
            u = k / n
            t = t0 + (t1 - t0) * u
            x = (1 - t) ** 2 * s[0] + 2 * (1 - t) * t * c[0] + t * t * e[0]
            y = (1 - t) ** 2 * s[1] + 2 * (1 - t) * t * c[1] + t * t * e[1]
            rad = 0.6 + rmax * (1 - u) ** 0.8 * min(1.0, u * 12 + 0.3)  # когти сужаются к концу
            ri = int(rad) + 1
            for yy in range(int(y) - ri, int(y) + ri + 1):
                if 0 <= yy < h2:
                    row = mask[yy]
                    for xx in range(int(x) - ri, int(x) + ri + 1):
                        if 0 <= xx < w2 and (xx - x) ** 2 + (yy - y) ** 2 <= rad * rad:
                            row[xx] = 1.0
    glow = _blur(mask, 9, 3)   # широкое свечение
    core = _blur(mask, 3, 2)   # более яркая размытая сердцевина
    gmax = max(max(r) for r in glow) or 1.0
    cmax = max(max(r) for r in core) or 1.0
    gf = [[min(1.0, v / gmax * 1.2) * 0.85 for v in r] for r in glow]
    cf = [[min(1.0, v / cmax) * 0.9 for v in r] for r in core]
    _CLAW_CACHE["f"] = (gf, cf)
    return gf, cf


def build_claws(th):
    """Сетка пикселей (в половинном разрешении) с размытыми царапинами в цветах темы."""
    gf, cf = claw_fields()
    bg, dk, rd = th["bgc"], th["glow"], th["core"]
    rows = []
    for grow, crow in zip(gf, cf):
        row = []
        for gv, cv in zip(grow, crow):
            r_ = bg[0] + (dk[0] - bg[0]) * gv
            g_ = bg[1] + (dk[1] - bg[1]) * gv
            b_ = bg[2] + (dk[2] - bg[2]) * gv
            row.append((int(r_ + (rd[0] - r_) * cv), int(g_ + (rd[1] - g_) * cv), int(b_ + (rd[2] - b_) * cv)))
        rows.append(row)
    return rows


def tone(rgb, th):
    """Подгоняет готовый цвет фона под тему: темнее для тёмных, светлее для светлой."""
    out = []
    for c in rgb:
        c = c * th["tmul"]
        out.append(int(c + (245 - c) * th["twhite"]))
    return tuple(out)


def build_gradient(kind, th):
    a, b = tone(GRADS[kind][0], th), tone(GRADS[kind][1], th)
    w, h = BW // 2, BH // 2
    rows = []
    for y in range(h):
        row = []
        ty = y / (h - 1) * .75
        for x in range(w):
            t = ty + x / (w - 1) * .25
            row.append((int(a[0] + (b[0] - a[0]) * t), int(a[1] + (b[1] - a[1]) * t), int(a[2] + (b[2] - a[2]) * t)))
        rows.append(row)
    return rows


def build_stars(th):
    w, h = BW // 2, BH // 2
    a, b = tone((4, 6, 18), th), tone((16, 18, 46), th)
    rows = []
    for y in range(h):
        t = y / (h - 1)
        c = (int(a[0] + (b[0] - a[0]) * t), int(a[1] + (b[1] - a[1]) * t), int(a[2] + (b[2] - a[2]) * t))
        rows.append([c] * w)
    rnd = random.Random(11)
    star = (110, 96, 140) if th["light"] else (255, 255, 255)
    for _ in range(170):
        x, y, k = rnd.randrange(1, w - 2), rnd.randrange(1, h - 2), rnd.random()
        v = .35 + .65 * k
        base = rows[y][x]
        rows[y][x] = tuple(int(base[i] + (star[i] - base[i]) * v) for i in range(3))
        if k > .86:  # несколько звёзд покрупнее
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                b2 = rows[y + dy][x + dx]
                rows[y + dy][x + dx] = tuple(int(b2[i] + (star[i] - b2[i]) * .35) for i in range(3))
    return rows


def build_grid(th):
    w, h = BW // 2, BH // 2
    bg, core = th["bgc"], th["core"]
    minor = tuple(int(bg[i] + (core[i] - bg[i]) * .09) for i in range(3))
    major = tuple(int(bg[i] + (core[i] - bg[i]) * .18) for i in range(3))
    rows = []
    for y in range(h):
        row = []
        for x in range(w):
            if x % 48 == 0 or y % 48 == 0:
                row.append(major)
            elif x % 12 == 0 or y % 12 == 0:
                row.append(minor)
            else:
                row.append(tuple(bg))
        rows.append(row)
    return rows


def dim_rows(rows, color, d):
    """Смешивает картинку с цветом темы: чем больше d (0..1), тем она темнее/спокойнее."""
    if d <= 0:
        return rows
    c0, c1, c2 = color
    k = 1 - d
    return [[(int(r * k + c0 * d), int(g * k + c1 * d), int(b * k + c2 * d)) for r, g, b in row] for row in rows]


def _ppm_pixels(path, w, h, master, bgc):
    """Запасной путь без Pillow: PNG/GIF читает сам tkinter, пиксели берём через PPM."""
    src = tk.PhotoImage(master=master, file=str(path))
    iw, ih = src.width(), src.height()
    k = max(1, int(min(iw / w, ih / h)))
    if k > 1:
        src = src.subsample(k, k)
        iw, ih = src.width(), src.height()
    ROOT.mkdir(parents=True, exist_ok=True)
    tmp = ROOT / "bg_tmp.ppm"
    src.write(str(tmp), format="ppm")
    data = tmp.read_bytes()
    tmp.unlink(missing_ok=True)
    m = re.match(rb"P6\s+(\d+)\s+(\d+)\s+(\d+)\s", data)
    if not m:
        raise RuntimeError("не удалось прочитать картинку")
    pw, ph = int(m.group(1)), int(m.group(2))
    body = data[m.end():]
    s = max(w / pw, h / ph)
    ox, oy = (pw - w / s) / 2, (ph - h / s) / 2
    rows = []
    for y in range(h):
        sy = min(ph - 1, max(0, int(oy + (y + .5) / s)))
        base = sy * pw * 3
        row = []
        for x in range(w):
            sx = min(pw - 1, max(0, int(ox + (x + .5) / s)))
            i = base + sx * 3
            row.append((body[i], body[i + 1], body[i + 2]))
        rows.append(row)
    return rows


def load_custom_pixels(path, master, bgc):
    """Картинка пользователя -> сетка пикселей 368x240 (обрезается под окно, без искажений)."""
    w, h = BW // 2, BH // 2
    if Image is not None:
        img = Image.open(path).convert("RGBA")
        plate = Image.new("RGBA", img.size, tuple(bgc) + (255,))
        img = Image.alpha_composite(plate, img).convert("RGB")
        iw, ih = img.size
        s = max(w / iw, h / ih)
        nw, nh = max(w, round(iw * s)), max(h, round(ih * s))
        resample = getattr(Image, "Resampling", Image).LANCZOS
        img = img.resize((nw, nh), resample)
        left, top = (nw - w) // 2, (nh - h) // 2
        img = img.crop((left, top, left + w, top + h))
        raw = img.tobytes()
        px = list(zip(raw[0::3], raw[1::3], raw[2::3]))
        return [px[y * w:(y + 1) * w] for y in range(h)]
    if str(path).lower().endswith((".jpg", ".jpeg", ".webp", ".bmp")):
        raise RuntimeError("для JPG и WebP нужен Pillow (pip install pillow), либо выбери PNG или GIF")
    return _ppm_pixels(path, w, h, master, bgc)


def make_base(kind, th, dim=0, pix=None):
    if kind == "claws":
        return build_claws(th)
    if kind in GRADS:
        return build_gradient(kind, th)
    if kind == "stars":
        return build_stars(th)
    if kind == "grid":
        return build_grid(th)
    if kind == "custom" and pix is not None:
        return dim_rows(pix, th["bgc"], dim / 100.0)
    return [[tuple(th["bgc"])] * (BW // 2) for _ in range(BH // 2)]


def compose_page(base, panels, th):
    """Накладывает полупрозрачные панели на фон: рисунок просвечивает сквозь них."""
    rows = [r[:] for r in base]
    pr, pg, pb = th["pnl"]
    a, rad = th["pa"], 6
    for x1, y1, x2, y2 in panels:
        xa, ya, xb, yb = x1 // 2, y1 // 2, x2 // 2, y2 // 2
        for y in range(ya, yb):
            row = rows[y]
            for x in range(xa, xb):
                dx = max(xa + rad - x, x - (xb - 1 - rad), 0)
                dy = max(ya + rad - y, y - (yb - 1 - rad), 0)
                if dx * dx + dy * dy > rad * rad:
                    continue
                r, g, b = row[x]
                row[x] = (int(pr * a + r * (1 - a)), int(pg * a + g * (1 - a)), int(pb * a + b * (1 - a)))
    return rows


def rows_to_tk(rows):
    return " ".join("{" + " ".join("#%02x%02x%02x" % p for p in row) + "}" for row in rows)


def make_small(base):
    """Рисунок фона сжимается до крошечной сетки и чуть размывается (считается один раз на рисунок)."""
    bh, bw = len(base), len(base[0])
    k = 8
    sw, sh = max(2, bw // k), max(2, bh // k)
    small = []
    for j in range(sh):
        row = []
        for i in range(sw):
            px = [base[y][x] for y in range(j * bh // sh, max(j * bh // sh + 1, (j + 1) * bh // sh))
                  for x in range(i * bw // sw, max(i * bw // sw + 1, (i + 1) * bw // sw))]
            n = len(px)
            row.append((sum(p[0] for p in px) / n, sum(p[1] for p in px) / n, sum(p[2] for p in px) / n))
        small.append(row)
    blurred = []  # ещё один проход 3x3, чтобы не осталось резких деталей
    for j in range(sh):
        row = []
        for i in range(sw):
            nb = [small[min(sh - 1, max(0, j + dj))][min(sw - 1, max(0, i + di))]
                  for dj in (-1, 0, 1) for di in (-1, 0, 1)]
            row.append(tuple(sum(p[c] for p in nb) / 9 for c in range(3)))
        blurred.append(row)
    return blurred, sw, sh


def upscale_fill(small, W, H, z=None):
    """Плавно растягивает маленькую размытую сетку на всё окно с сохранением пропорций.
    Вернёт (строка пикселей, ширина, высота, зум)."""
    blurred, sw, sh = small
    z = z or (4 if W * H <= 2500000 else 8)
    gw, gh = -(-W // z), -(-H // z)
    sc = max(gw / sw, gh / sh)  # «cover»: рисунок закрывает окно целиком
    cols = []
    for x in range(gw):
        fx = min(sw - 1.0, max(0.0, (x + .5 - gw / 2) / sc + sw / 2 - .5))
        i0 = int(fx)
        cols.append((i0, min(sw - 1, i0 + 1), fx - i0))
    rows = []
    for y in range(gh):
        fy = min(sh - 1.0, max(0.0, (y + .5 - gh / 2) / sc + sh / 2 - .5))
        j0 = int(fy)
        ty = fy - j0
        ra, rb = blurred[j0], blurred[min(sh - 1, j0 + 1)]
        mid = [tuple(ra[i][c] * (1 - ty) + rb[i][c] * ty for c in range(3)) for i in range(sw)]
        row = []
        for i0, i1, tx in cols:
            a, b = mid[i0], mid[i1]
            row.append((int(a[0] + (b[0] - a[0]) * tx), int(a[1] + (b[1] - a[1]) * tx),
                        int(a[2] + (b[2] - a[2]) * tx)))
        rows.append(row)
    return rows_to_tk(rows), gw, gh, z


def thumb_rows(rows, tw, th_):
    """Уменьшенная копия сетки для превью плитки."""
    h, w = len(rows), len(rows[0])
    return [[rows[min(h - 1, int((y + .5) * h / th_))][min(w - 1, int((x + .5) * w / tw))] for x in range(tw)]
            for y in range(th_)]


# ───────────────────────── оптимизации: моды с Modrinth ─────────────────────────
MR_API = "https://api.modrinth.com/v2"
MR_HEADERS = {"User-Agent": "EmberLauncher/1.0 (personal launcher)"}
GREEN, RED, BLUE, GREY = "#3ecf6e", "#e5484d", "#3b8bff", "#7a6c6c"
OW, OH, RH = 644, 312, 54  # размер списка и высота строки

# (slug на Modrinth, название, описание). Список можно дополнять: достаточно добавить строку.
CATALOG = [
    ("fabric-api", "Fabric API", "Нужен большинству модов"),
    ("sodium", "Sodium", "Главный мод на FPS: новый движок отрисовки"),
    ("lithium", "Lithium", "Оптимизация игровой логики"),
    ("ferrite-core", "FerriteCore", "Меньше оперативной памяти на игру"),
    ("entityculling", "Entity Culling", "Не рисует то, что скрыто за стенами"),
    ("immediatelyfast", "ImmediatelyFast", "Быстрее интерфейс, текст и частицы"),
    ("modernfix", "ModernFix", "Быстрый запуск и меньше памяти"),
    ("krypton", "Krypton", "Быстрее сетевой стек"),
    ("c2me-fabric", "C2ME", "Многопоточная загрузка чанков"),
    ("moreculling", "More Culling", "Больше отсечения невидимых граней"),
    ("dynamic-fps", "Dynamic FPS", "Снижает нагрузку, когда окно не в фокусе"),
    ("ebe", "Enhanced Block Entities", "Быстрые сундуки, таблички и кровати"),
    ("sodium-extra", "Sodium Extra", "Дополнительные настройки для Sodium"),
    ("iris", "Iris Shaders", "Шейдеры, совместимые с Sodium"),
    ("indium", "Indium", "Совместимость Sodium с модами моделей"),
    ("cull-leaves", "Cull Leaves", "Меньше отрисовки листвы"),
    ("noisium", "Noisium", "Быстрее генерация мира"),
    ("vmp-fabric", "VMP", "Оптимизация серверной части"),
    ("scalablelux", "ScalableLux", "Быстрый движок освещения"),
    ("badoptimizations", "BadOptimizations", "Мелкие оптимизации отрисовки"),
    ("memoryleakfix", "MemoryLeakFix", "Чинит утечки памяти"),
    ("fast-ip-ping", "Fast IP Ping", "Быстрое обновление списка серверов"),
    ("ksyxis", "Ksyxis", "Быстрее загрузка мира"),
    ("smoothboot-reloaded", "Smooth Boot", "Меньше нагрузки при запуске"),
    ("exordium", "Exordium", "Ускоряет отрисовку интерфейса"),
    ("clumps", "Clumps", "Склеивает шарики опыта, меньше лагов"),
    ("lazydfu", "LazyDFU", "Быстрее запуск (старые версии)"),
    ("starlight", "Starlight", "Быстрое освещение (старые версии)"),
]


def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def mix(a, b, t):
    """Плавный переход между двумя цветами (#rrggbb), t от 0 до 1."""
    t = max(0.0, min(1.0, t))
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * t) for x, y in zip(hex_rgb(a), hex_rgb(b)))


def ease(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def approach(v, goal, k=.25, eps=.01):
    """Шаг плавного движения значения v к цели goal."""
    v += (goal - v) * k
    return goal if abs(goal - v) < eps else v


def animate(widget, owner, step):
    """Вызывает step() каждые 16 мс, пока она возвращает True (идёт анимация)."""
    if getattr(owner, "_running", False):
        return
    owner._running = True

    def loop():
        try:
            again = step()
        except Exception:
            again = False
        if again:
            try:
                widget.after(16, loop)
                return
            except Exception:
                pass
        owner._running = False
    loop()


def short(v, n=12):
    v = str(v)
    return v if len(v) <= n else v[:n - 1] + "…"


def mr_versions(project, mc, loaders=("fabric",)):
    """Версии мода под Fabric и версию игры mc (новые первыми)."""
    r = requests.get(f"{MR_API}/project/{project}/version", headers=MR_HEADERS, timeout=20,
                     params={"game_versions": json.dumps([mc]), "loaders": json.dumps(list(loaders))})
    if r.status_code == 404:
        return []
    r.raise_for_status()
    return r.json()


def mr_pick(vs):
    for v in vs:
        if v.get("version_type") == "release":
            return v
    return vs[0] if vs else None


def mr_download(ver, dest):
    files = ver.get("files") or []
    if not files:
        raise RuntimeError("у этой версии мода нет файла")
    f = next((x for x in files if x.get("primary")), files[0])
    dest.mkdir(parents=True, exist_ok=True)
    target = dest / f["filename"]
    if target.exists() or (dest / (f["filename"] + ".disabled")).exists():
        return f["filename"]
    tmp = dest / (f["filename"] + ".part")
    sha1 = hashlib.sha1()
    with requests.get(f["url"], headers=MR_HEADERS, stream=True, timeout=30) as r:
        r.raise_for_status()
        with tmp.open("wb") as out:
            for chunk in r.iter_content(65536):
                out.write(chunk)
                sha1.update(chunk)
    want = (f.get("hashes") or {}).get("sha1")
    if want and want != sha1.hexdigest():
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"{f['filename']}: файл скачался повреждённым, попробуй ещё раз")
    os.replace(tmp, target)
    return f["filename"]


def mr_install_deps(ver, mc, seen, cfg, loaders=("fabric",)):
    """Скачивает обязательные зависимости мода (например, Fabric API)."""
    for d in ver.get("dependencies") or []:
        pid = d.get("project_id")
        if d.get("dependency_type") != "required" or not pid or pid in seen:
            continue
        seen.add(pid)
        dv = mr_pick(mr_versions(pid, mc, loaders))
        if not dv:
            continue
        name = mr_download(dv, MODS_DIR)
        if name not in cfg["opt_deps"]:
            cfg["opt_deps"].append(name)
        mr_install_deps(dv, mc, seen, cfg, loaders)


def mr_project_versions(project, loaders, mc=None):
    """Все версии мода под загрузчики (и, если указана, версию игры)."""
    params = {"loaders": json.dumps(list(loaders))}
    if mc:
        params["game_versions"] = json.dumps([mc])
    r = requests.get(f"{MR_API}/project/{project}/version", headers=MR_HEADERS, timeout=25, params=params)
    if r.status_code == 404:
        return []
    r.raise_for_status()
    return r.json()


def fmt_num(n):
    try:
        n = int(n)
    except (TypeError, ValueError):
        return ""
    if n >= 1000000:
        return f"{n / 1000000:.1f}M".replace(".0M", "M")
    if n >= 1000:
        return f"{n / 1000:.1f}K".replace(".0K", "K")
    return str(n)


def fmt_date(s):
    m = re.match(r"(\d{4})-(\d\d)-(\d\d)", s or "")
    return f"{m.group(3)}.{m.group(2)}.{m.group(1)}" if m else ""


def mc_range(gv):
    rel = sorted((g for g in gv if RELEASE_RE.match(g)), key=vkey)
    if not rel:
        return short(gv[0], 16) if gv else ""
    return rel[0] if len(rel) == 1 else f"{rel[0]}–{rel[-1]}"


# ───────────────────────── загрузчики: Fabric, Quilt, Forge, NeoForge, OptiFine ─────────────────────────
RELEASE_RE = re.compile(r"^\d+\.\d+(\.\d+)?$")


def vkey(v):
    return tuple(int(x) for x in re.findall(r"\d+", v))


def changelog_items(ver=None):
    """Записи «Что нового» для версии; если для неё записи нет, берём ближайшую более раннюю."""
    ver = ver or LAUNCHER_VERSION
    if ver in CHANGELOG:
        return CHANGELOG[ver]
    older = [k for k in CHANGELOG if vkey(k) <= vkey(ver)]
    if older:
        return CHANGELOG[max(older, key=vkey)]
    return []


def neo_prefix(mc):
    """1.21.1 -> «21.1.» (так начинаются версии NeoForge для этой игры)."""
    parts = mc.split(".")
    return f"{parts[1]}.{parts[2] if len(parts) > 2 else 0}."


def legacy_fabric_mc_versions():
    """Старые релизы игры от 1.0.0 до 1.13.2: их добавляем в обычный список Fabric (ставит Legacy Fabric)."""
    try:
        return sorted((v["id"] for v in mll.utils.get_version_list()
                       if v.get("type") == "release" and RELEASE_RE.match(v["id"])
                       and FABRIC_OLD_MIN <= vkey(v["id"]) < FABRIC_NATIVE_MIN), key=vkey, reverse=True)
    except Exception:
        write_log("legacy_fabric_mc_versions\n" + traceback.format_exc())
        return []


def install_legacy_fabric(ver, d, cb):
    """Fabric для Minecraft старше 1.14: профиль берём у Legacy Fabric, как это делает Legacy Launcher."""
    try:
        r = requests.get(f"{LEGACY_FABRIC_META}/loader/{ver}", headers=MR_HEADERS, timeout=20)
        r.raise_for_status()
        loaders = r.json()
    except Exception as e:
        raise RuntimeError(f"Не удалось получить Fabric для {ver} (нужен интернет).\n({e})")
    if not loaders:
        raise RuntimeError(f"Для Minecraft {ver} Fabric пока нет. Выбери версию новее "
                           "или другой загрузчик (например, Forge).")
    lv = loaders[0]["loader"]["version"]
    cb.get("setStatus", lambda s: None)(f"Ставлю Fabric {lv} для {ver}…")
    try:
        r = requests.get(f"{LEGACY_FABRIC_META}/loader/{ver}/{lv}/profile/json", headers=MR_HEADERS, timeout=30)
        r.raise_for_status()
        prof = r.json()
    except Exception as e:
        raise RuntimeError(f"Не удалось скачать профиль Fabric для {ver}.\n({e})")
    if not (GAME_DIR / "versions" / ver / f"{ver}.jar").is_file():
        mll.install.install_minecraft_version(ver, d, callback=cb)
    vid = prof["id"]
    vdir = Path(d) / "versions" / vid
    vdir.mkdir(parents=True, exist_ok=True)
    (vdir / f"{vid}.json").write_text(json.dumps(prof, indent=2), encoding="utf-8")
    mll.install.install_minecraft_version(vid, d, callback=cb)


def list_loader_mc_versions(loader, all_=False):
    """Версии игры, на которые есть этот загрузчик (новые первыми)."""
    if loader in ("fabric", "quilt"):
        lib = mll.fabric if loader == "fabric" else mll.quilt
        if all_ and hasattr(lib, "get_all_minecraft_versions"):
            allv = [str(v) for v in lib.get_all_minecraft_versions()]  # порядок серверов: от новых к старым
            if loader == "fabric":
                have = set(allv)
                allv += [v for v in legacy_fabric_mc_versions() if v not in have]
            return allv
        vs = set(lib.get_stable_minecraft_versions())
        if loader == "fabric":
            vs |= set(legacy_fabric_mc_versions())
    elif loader == "forge":
        vs = set()
        for v in mll.forge.list_forge_versions():
            try:
                if not mll.forge.supports_automatic_install(v):
                    continue
            except Exception:
                pass
            vs.add(v.split("-")[0])
    elif loader == "neoforge":
        r = requests.get(NEOFORGE_META, headers=MR_HEADERS, timeout=20)
        r.raise_for_status()
        vs = set()
        for v in r.json().get("versions", []):
            parts = v.split("-")[0].split(".")
            if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit() and 20 <= int(parts[0]) <= 21:
                vs.add("1." + parts[0] + ("" if parts[1] == "0" else "." + parts[1]))
    else:
        return []
    return sorted((v for v in vs if RELEASE_RE.match(v)), key=vkey, reverse=True)


def optifine_mc_versions():
    """Версии игры, для которых OptiFine уже установлен в папку игры."""
    d = GAME_DIR / "versions"
    if not d.is_dir():
        return []
    out = {x.name.split("-")[0] for x in d.iterdir() if x.is_dir() and "optifine" in x.name.lower()}
    return sorted(out, key=vkey, reverse=True)


def ensure_profiles():
    """Установщикам Forge/NeoForge/OptiFine нужен файл launcher_profiles.json."""
    GAME_DIR.mkdir(parents=True, exist_ok=True)
    prof = GAME_DIR / "launcher_profiles.json"
    if not prof.exists():
        prof.write_text('{"profiles": {}, "version": 3}', encoding="utf-8")


def _with_java(fn, *a, java=None, **k):
    try:
        return fn(*a, java=java, **k)
    except TypeError:
        return fn(*a, **k)


def install_loader(loader, ver, cb, java=None):
    d = str(GAME_DIR)
    if loader in ("forge", "neoforge"):
        ensure_profiles()
    if loader == "fabric":
        if vkey(ver) < FABRIC_NATIVE_MIN:
            install_legacy_fabric(ver, d, cb)
        else:
            mll.fabric.install_fabric(ver, d, callback=cb)
    elif loader == "quilt":
        mll.quilt.install_quilt(ver, d, callback=cb)
    elif loader == "forge":
        fv = mll.forge.find_forge_version(ver)
        if not fv:
            raise RuntimeError(f"Для Forge нет сборки под Minecraft {ver}.")
        if not mll.forge.supports_automatic_install(fv):
            raise RuntimeError(f"Forge для {ver} не ставится автоматически, выбери версию новее.")
        _with_java(mll.forge.install_forge_version, fv, d, callback=cb, java=java)
    elif loader == "neoforge":
        if not hasattr(mll, "mod_loader"):
            raise RuntimeError("Для NeoForge нужна свежая библиотека: pip install -U minecraft-launcher-lib, "
                               "потом пересобери лаунчер.")
        ml = mll.mod_loader.get_mod_loader("neoforge")
        _with_java(ml.install, ver, d, callback=cb, java=java)


# ───────────────────────── иконки (рисуются кодом) ─────────────────────────
def cube_polys(cx, cy, s):
    k = 0.87 * s
    top = [(cx, cy - s), (cx + k, cy - s / 2), (cx, cy), (cx - k, cy - s / 2)]
    left = [(cx - k, cy - s / 2), (cx, cy), (cx, cy + s), (cx - k, cy + s / 2)]
    right = [(cx, cy), (cx + k, cy - s / 2), (cx + k, cy + s / 2), (cx, cy + s)]
    return top, left, right


def flat(poly):
    return [v for p in poly for v in p]


def draw_icon(c, name, cx, cy, s, color, tag="icon"):
    """Рисует иконку на Canvas. s: половина размера. Все линии со скруглёнными концами и углами."""
    w = 2
    ln = dict(fill=color, width=w, capstyle="round", joinstyle="round", tags=tag)   # контурная линия
    pg = dict(fill="", outline=color, width=w, joinstyle="round", tags=tag)         # контурный многоугольник
    if name == "play":
        c.create_polygon(cx - s * .5, cy - s * .8, cx - s * .5, cy + s * .8, cx + s * .85, cy,
                         fill=color, outline=color, width=3, joinstyle="round", tags=tag)
    elif name == "mods":  # объёмный куб
        k = .87 * s
        c.create_polygon(cx, cy - s, cx + k, cy - s / 2, cx + k, cy + s / 2, cx, cy + s,
                         cx - k, cy + s / 2, cx - k, cy - s / 2, **pg)
        c.create_line(cx - k, cy - s / 2, cx, cy, cx + k, cy - s / 2, **ln)
        c.create_line(cx, cy, cx, cy + s, **ln)
    elif name == "bedrock":  # три слоя породы
        k = .95 * s
        c.create_polygon(cx, cy - s * .85, cx + k, cy - s * .35, cx, cy + s * .15, cx - k, cy - s * .35, **pg)
        c.create_line(cx - k, cy + s * .05, cx, cy + s * .55, cx + k, cy + s * .05, **ln)
        c.create_line(cx - k, cy + s * .45, cx, cy + s * .95, cx + k, cy + s * .45, **ln)
    elif name == "gear":  # шестерёнка с 8 зубьями
        pts = []
        n, ro, ri = 8, s * 1.0, s * .72
        for i in range(n):
            a = i * 2 * math.pi / n
            for da, r in ((-.30, ri), (-.17, ro), (.17, ro), (.30, ri)):
                pts += [cx + math.cos(a + da) * r, cy + math.sin(a + da) * r]
        c.create_polygon(*pts, **pg)
        r = s * .32
        c.create_oval(cx - r, cy - r, cx + r, cy + r, outline=color, width=w, tags=tag)
    elif name == "folder":
        c.create_polygon(cx - s, cy - s * .6, cx - s * .3, cy - s * .6, cx - s * .05, cy - s * .3,
                         cx + s, cy - s * .3, cx + s, cy + s * .7, cx - s, cy + s * .7, **pg)
    elif name == "plus":
        c.create_line(cx - s * .8, cy, cx + s * .8, cy, fill=color, width=3, capstyle="round", tags=tag)
        c.create_line(cx, cy - s * .8, cx, cy + s * .8, fill=color, width=3, capstyle="round", tags=tag)
    elif name == "trash":
        c.create_line(cx - s * .8, cy - s * .6, cx + s * .8, cy - s * .6, **ln)
        c.create_line(cx - s * .25, cy - s * .6, cx - s * .25, cy - s * .9,
                      cx + s * .25, cy - s * .9, cx + s * .25, cy - s * .6, **ln)
        c.create_polygon(cx - s * .6, cy - s * .6, cx + s * .6, cy - s * .6, cx + s * .45, cy + s * .9,
                         cx - s * .45, cy + s * .9, **pg)
    elif name == "user":  # голова и плечи
        c.create_oval(cx - s * .42, cy - s * .95, cx + s * .42, cy - s * .11, outline=color, width=w, tags=tag)
        c.create_line(cx - s * .9, cy + s * .95, cx - s * .8, cy + s * .5, cx - s * .4, cy + s * .2,
                      cx + s * .4, cy + s * .2, cx + s * .8, cy + s * .5, cx + s * .9, cy + s * .95,
                      smooth=True, **ln)
    elif name == "bolt":  # молния
        c.create_polygon(cx + .3 * s, cy - s, cx - .6 * s, cy + .15 * s, cx - .05 * s, cy + .15 * s,
                         cx - .3 * s, cy + s, cx + .65 * s, cy - .25 * s, cx + .05 * s, cy - .25 * s, **pg)
    elif name == "globe":
        r = s * .92
        c.create_oval(cx - r, cy - r, cx + r, cy + r, outline=color, width=w, tags=tag)
        c.create_oval(cx - r * .42, cy - r, cx + r * .42, cy + r, outline=color, width=w, tags=tag)
        c.create_line(cx - r, cy, cx + r, cy, **ln)
        for dy in (-.5, .5):
            hw = math.sqrt(1 - dy * dy) * r
            c.create_line(cx - hw, cy + dy * r, cx + hw, cy + dy * r, **ln)
    elif name == "code":  # </>
        c.create_line(cx - s * .4, cy - s * .65, cx - s, cy, cx - s * .4, cy + s * .65, **ln)
        c.create_line(cx + s * .4, cy - s * .65, cx + s, cy, cx + s * .4, cy + s * .65, **ln)
        c.create_line(cx + s * .2, cy - s * .8, cx - s * .2, cy + s * .8, **ln)
    elif name == "help":  # круг со знаком вопроса
        c.create_oval(cx - s, cy - s, cx + s, cy + s, outline=color, width=w, tags=tag)
        c.create_text(cx, cy + .5, text="?", fill=color, font=(FONT, max(7, int(s * 1.5)), "bold"), tags=tag)
    elif name == "update":  # круговая стрелка обновления с искрой в центре
        r = s * .88
        c.create_arc(cx - r, cy - r, cx + r, cy + r, start=55, extent=275, style="arc", outline=color, width=w,
                     tags=tag)
        ex, ey = cx + math.cos(math.radians(330)) * r, cy - math.sin(math.radians(330)) * r
        dx, dy, px, py = .5, -.866, .866, .5          # направление движения и перпендикуляр в конце дуги
        c.create_polygon(ex + dx * s * .55, ey + dy * s * .55, ex + px * s * .42, ey + py * s * .42,
                         ex - px * s * .42, ey - py * s * .42, fill=color, outline=color, width=1,
                         joinstyle="round", tags=tag)
        k = s * .4   # четырёхконечная искра
        c.create_polygon(cx, cy - k, cx + k * .28, cy - k * .28, cx + k, cy, cx + k * .28, cy + k * .28,
                         cx, cy + k, cx - k * .28, cy + k * .28, cx - k, cy, cx - k * .28, cy - k * .28,
                         fill=color, outline=color, width=1, joinstyle="round", tags=tag)
    elif name == "logo":
        top, left, right = cube_polys(cx, cy, s)
        c.create_polygon(flat(top), fill=COL["accent_l"], outline="", tags=tag)
        c.create_polygon(flat(left), fill=COL["accent"], outline="", tags=tag)
        c.create_polygon(flat(right), fill=COL["accent_d"], outline="", tags=tag)


def _inside(x, y, poly):
    res, n, j = False, len(poly), len(poly) - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            res = not res
        j = i
    return res


def make_window_icon():
    """Иконка окна: тот же куб, посчитанный попиксельно."""
    img = tk.PhotoImage(width=64, height=64)
    top, left, right = cube_polys(32, 32, 27)
    for y in range(64):
        for x in range(64):
            for poly, color in ((top, COL["accent_l"]), (left, COL["accent"]), (right, COL["accent_d"])):
                if _inside(x + .5, y + .5, poly):
                    img.put(color, (x, y))
                    break
    return img


# ───────────────────────── скин Ely.by: фигурка и голова ─────────────────────────
SKIN_URLS = ("https://skinsystem.ely.by/skins/{}.png", "http://skinsystem.ely.by/skins/{}.png")


def _copy(dst, src, box, to, z):
    dst.tk.call(str(dst), "copy", str(src), "-from", *box, "-to", *to, "-zoom", z)


def build_figure(raw, z=5):
    """Вид спереди: голова, тело, руки и ноги вместе со вторым слоем одежды."""
    new = raw.height() >= 64
    slim = False
    if new:
        try:
            slim = bool(raw.transparency_get(51, 17))  # у тонких рук (Alex) здесь пусто
        except Exception:
            slim = False
    aw = 3 if slim else 4
    img = tk.PhotoImage(width=16 * z, height=32 * z)

    def put(box, x, y):
        _copy(img, raw, box, (x * z, y * z), z)
    put((4, 20, 8, 32), 4, 20)
    put((20, 52, 24, 64) if new else (4, 20, 8, 32), 8, 20)
    if new:
        put((4, 36, 8, 48), 4, 20)
        put((4, 52, 8, 64), 8, 20)
    put((20, 20, 28, 32), 4, 8)
    if new:
        put((20, 36, 28, 48), 4, 8)
    put((44, 20, 44 + aw, 32), 4 - aw, 8)
    put((36, 52, 36 + aw, 64) if new else (44, 20, 44 + aw, 32), 12, 8)
    if new:
        put((44, 36, 44 + aw, 48), 4 - aw, 8)
        put((52, 52, 52 + aw, 64), 12, 8)
    put((8, 8, 16, 16), 4, 0)
    put((40, 8, 48, 16), 4, 0)
    return img


def build_head(raw, z=4):
    img = tk.PhotoImage(width=8 * z, height=8 * z)
    _copy(img, raw, (8, 8, 16, 16), (0, 0), z)
    _copy(img, raw, (40, 8, 48, 16), (0, 0), z)
    return img


def _png_rgba(w, h, raw):
    """Собирает PNG с прозрачностью из готовых строк (без Pillow): Tk умеет показывать такое из data=."""
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 1)) + chunk(b"IEND", b""))


class Skin3D:
    """Лёгкий 3D-вид скина: игрок крутится вокруг вертикальной оси. Считается на чистом Python:
    грани рисуются от дальних к ближним в строки пикселей, затем кодируются в PNG."""
    Z, W, H = 5, 120, 160

    def __init__(self, raw):
        new = raw.height() >= 64
        slim = False
        if new:
            try:
                slim = bool(raw.transparency_get(51, 17))   # у тонких рук (Alex) здесь пусто
            except Exception:
                slim = False
        self.tex = []
        for y in range(raw.height()):
            row = []
            for x in range(64):
                try:
                    if raw.transparency_get(x, y):
                        row.append(None)
                        continue
                except Exception:
                    pass
                g = raw.get(x, y)
                if isinstance(g, str):
                    g = [int(v) for v in g.split()]
                row.append(bytes((g[0], g[1], g[2], 255)))
            self.tex.append(row)
        aw = 3 if slim else 4
        # (u, v, w, h, d,  x0, x1,  верхняя строка, z0, z1,  внешний слой, отражение)
        B = []

        def add(uv, size, xs, top, z, over=False, mirror=False):
            B.append((uv[0], uv[1], size[0], size[1], size[2], xs[0], xs[1], top, z[0], z[1], over, mirror))
        add((0, 0), (8, 8, 8), (-4, 4), 0, (-4, 4))
        add((32, 0), (8, 8, 8), (-4.5, 4.5), 0, (-4.5, 4.5), True)
        add((16, 16), (8, 12, 4), (-4, 4), 8, (-2, 2))
        add((40, 16), (aw, 12, 4), (-4 - aw, -4), 8, (-2, 2))
        add((0, 16), (4, 12, 4), (-4, 0), 20, (-2, 2))
        if new:
            add((16, 32), (8, 12, 4), (-4.5, 4.5), 8, (-2.5, 2.5), True)
            add((40, 32), (aw, 12, 4), (-4.5 - aw, -3.5), 8, (-2.5, 2.5), True)
            add((0, 32), (4, 12, 4), (-4.5, .5), 20, (-2.5, 2.5), True)
            add((32, 48), (aw, 12, 4), (4, 4 + aw), 8, (-2, 2))
            add((16, 48), (4, 12, 4), (0, 4), 20, (-2, 2))
            add((48, 48), (aw, 12, 4), (3.5, 4.5 + aw), 8, (-2.5, 2.5), True)
            add((0, 48), (4, 12, 4), (-.5, 4.5), 20, (-2.5, 2.5), True)
        else:   # старый скин 64x32: левые руки и ноги — зеркальные копии правых
            add((40, 16), (aw, 12, 4), (4, 4 + aw), 8, (-2, 2), False, True)
            add((0, 16), (4, 12, 4), (0, 4), 20, (-2, 2), False, True)
        self.boxes = B

    def png(self, ang):
        s, c = math.sin(ang), math.cos(ang)
        Z, W = self.Z, self.W
        ox = W / 2
        rows = [bytearray(W * 4) for _ in range(32)]
        faces = []
        for (u, v, w, h, d, x0, x1, top, z0, z1, over, mir) in self.boxes:
            for kind, nd in (("f", c), ("b", -c), ("r", s), ("l", -s)):
                if nd <= .02:
                    continue   # грань смотрит от нас — не рисуем
                if kind == "f":
                    (xa, za), (xb, zb), reg = (x0, z1), (x1, z1), (u + d, v + d, w)
                elif kind == "b":
                    (xa, za), (xb, zb), reg = (x1, z0), (x0, z0), (u + 2 * d + w, v + d, w)
                elif kind == "r":
                    (xa, za), (xb, zb), reg = (x0, z0), (x0, z1), (u, v + d, d)
                else:
                    (xa, za), (xb, zb), reg = (x1, z1), (x1, z0), (u + d + w, v + d, d)
                if mir and kind in "rl":   # у зеркального конечности боковые грани меняются местами
                    reg = (u + d + w, v + d, d) if kind == "r" else (u, v + d, d)
                depth = ((-xa * s + za * c) + (-xb * s + zb * c)) / 2 + (.3 if over else 0)
                faces.append((depth, xa * c + za * s, xb * c + zb * s, reg, h, top, mir))
        faces.sort(key=lambda f: f[0])
        tex = self.tex
        for _, X0, X1, (rx, ry, fw), fh, top, mir in faces:
            sx0, sx1 = ox + X0 * Z, ox + X1 * Z
            span = sx1 - sx0
            if span < .5:
                continue
            for px in range(max(0, int(math.ceil(sx0 - .5))), min(W, int(math.floor(sx1 - .5)) + 1)):
                uu = min(fw - 1, max(0, int((px + .5 - sx0) / span * fw)))
                if mir:
                    uu = fw - 1 - uu
                a = px * 4
                for r in range(fh):
                    col = tex[ry + r][rx + uu]
                    if col is not None:
                        rows[top + r][a:a + 4] = col
        raw = bytearray()
        for r in range(32):
            raw += (b"\x00" + bytes(rows[r])) * Z
        return _png_rgba(W, 32 * Z, bytes(raw))


# ───────────────────────── свои виджеты (рисуются на canvas) ─────────────────────────
def rrect_pts(x1, y1, x2, y2, r):
    return [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2,
            x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]


def rrect(c, x1, y1, x2, y2, r, **kw):
    return c.create_polygon(rrect_pts(x1, y1, x2, y2, r), smooth=True, **kw)


def draw_check(c, cx, cy, r=7.0, color=None, tags=""):
    """Маленькая зелёная галочка в кружке: «эта версия установлена»."""
    c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=color or GREEN, outline="", tags=tags)
    k = r / 7.0
    c.create_line(cx - 3.2 * k, cy + .2 * k, cx - .8 * k, cy + 2.8 * k, cx + 3.6 * k, cy - 2.6 * k,
                  fill="#ffffff", width=max(1, round(1.6 * k)), tags=tags)


def place_check(c, oval, line, cx, cy, r):
    """Двигает уже созданную галочку (кружок + штрих), не пересоздавая её."""
    k = r / 7.0
    c.coords(oval, cx - r, cy - r, cx + r, cy + r)
    c.coords(line, cx - 3.2 * k, cy + .2 * k, cx - .8 * k, cy + 2.8 * k, cx + 3.6 * k, cy - 2.6 * k)
    c.itemconfig(line, width=max(1, round(1.6 * k)))


def remap_canvas(c, mp):
    """Перекрашивает всё на canvas по словарю {старый цвет: новый}: так тема меняется плавно, без пересборки."""
    for it in c.find_all():
        if c.type(it) in ("image", "window") or "keep" in c.gettags(it):
            continue
        for opt in ("fill", "outline"):
            try:
                col = c.itemcget(it, opt)
            except tk.TclError:
                continue
            nc = mp.get(str(col).lower()) if col else None
            if nc:
                c.itemconfig(it, **{opt: nc})


class Nav(tk.Canvas):
    """Кнопка боковой панели: иконка и подпись, плавное наведение и выбор."""

    def __init__(self, master, icon, label, command):
        super().__init__(master, width=SIDE, height=NAVH, bg=COL["panel"], highlightthickness=0, cursor="hand2")
        self.icon, self.label, self.command = icon, label, command
        self.hv = self.hg = self.av = self.ag = 0.0
        self.bind("<Enter>", lambda e: self.go(hg=1.0))
        self.bind("<Leave>", lambda e: self.go(hg=0.0))
        self.bind("<ButtonRelease-1>", lambda e: self.command())
        self.draw()

    def go(self, **kw):
        self.__dict__.update(kw)
        animate(self, self, self.step)

    def set_active(self, on):
        self.go(ag=1.0 if on else 0.0)

    def step(self):
        self.hv = approach(self.hv, self.hg, .3)
        self.av = approach(self.av, self.ag, .22)
        self.draw()
        return self.hv != self.hg or self.av != self.ag

    def draw(self):
        self.delete("all")
        t = UI["t"]
        if t > .01:   # новый интерфейс: сама кнопка — скруглённая плавающая таблетка с подсветкой
            base = mix(COL["panel"], COL["bg"], t)
            self.configure(bg=base)
            pill = mix(mix(base, COL["hover"], self.hv * t), mix(COL["card"], COL["accent_d"], .35), self.av * t)
            if self.hv * t > .02 or self.av * t > .02:
                rrect(self, 9, 3, SIDE - 9, NAVH - 3, 14, fill=pill,
                      outline=mix(pill, COL["accent"], self.av * t * .9), tags="pill")
        else:
            self.configure(bg=mix(mix(COL["panel"], COL["hover"], self.hv), COL["card"], self.av))
        col = mix(mix(COL["muted"], COL["text"], self.hv), COL["accent_l"], self.av)
        if self.av > .01 and t < .99:
            h = 40 * self.av * (1 - t)
            self.create_rectangle(0, NAVH / 2 - h / 2, 3, NAVH / 2 + h / 2, fill=COL["accent"], outline="")
        draw_icon(self, self.icon, SIDE // 2, NAVH * .39 - 1.5 * self.hv, 10, col)
        self.create_text(SIDE // 2, NAVH - 13, text=self.label, fill=col, font=(FONT, 8))


class NavTop(Nav):
    """Кнопка верхней панели (новый интерфейс): иконка над подписью, скруглённая подсветка и красная черта у выбранной."""

    def __init__(self, master, icon, label, command):
        tk.Canvas.__init__(self, master, width=NTW, height=TOPH - 8, bg=COL["panel"], highlightthickness=0, cursor="hand2")
        self.icon, self.label, self.command = icon, label, command
        self.hv = self.hg = self.av = self.ag = 0.0
        self.bind("<Enter>", lambda e: self.go(hg=1.0))
        self.bind("<Leave>", lambda e: self.go(hg=0.0))
        self.bind("<ButtonRelease-1>", lambda e: self.command())
        self.draw()

    def draw(self):
        self.delete("all")
        bg = COL["panel"]
        self.configure(bg=bg)
        pill = mix(mix(bg, COL["hover"], self.hv), mix(COL["card"], COL["accent_d"], .35), self.av)
        if self.hv > .02 or self.av > .02:
            rrect(self, 4, 3, NTW - 4, TOPH - 11, 14, fill=pill, outline=mix(pill, COL["accent"], self.av * .9))
        col = mix(mix(COL["muted"], COL["text"], self.hv), COL["accent_l"], self.av)
        if self.av > .01:
            w = 26 * self.av
            rrect(self, NTW / 2 - w / 2, TOPH - 14, NTW / 2 + w / 2, TOPH - 11, 1, fill=COL["accent"], outline="")
        draw_icon(self, self.icon, NTW // 2, (TOPH - 8) * .36 - 1.5 * self.hv, 9, col)
        self.create_text(NTW // 2, TOPH - 22, text=self.label, fill=col, font=(FONT, 8))


class CButton:
    """Скруглённая кнопка на canvas: плавно светлеет при наведении и темнеет при нажатии."""

    def __init__(self, cv, x, y, w, h, text, command, icon=None, primary=True, size=11, enabled=True, extra=None):
        self.cv, self.x, self.y, self.w, self.h = cv, x, y, w, h
        self.text, self.command, self.icon = text, command, icon
        self.primary, self.size, self.enabled, self.extra = primary, size, enabled, extra
        self.tag = "btn%d" % id(self)
        self.hv = self.hg = self.pv = self.pg = 0.0
        self.shape = None
        self.draw()
        cv.tag_bind(self.tag, "<Enter>", lambda e: self.go(hg=1.0))
        cv.tag_bind(self.tag, "<Leave>", lambda e: self.go(hg=0.0, pg=0.0))
        cv.tag_bind(self.tag, "<ButtonPress-1>", lambda e: self.go(pg=1.0))
        cv.tag_bind(self.tag, "<ButtonRelease-1>", self.release)

    def release(self, e):
        self.go(pg=0.0)
        if self.enabled:
            self.command()

    def go(self, **kw):
        if self.enabled:
            self.__dict__.update(kw)
            animate(self.cv, self, self.step)

    def fill(self):
        if not self.enabled:
            return COL["off"]
        base, hov, prs = ((COL["accent"], COL["accent_h"], COL["accent_d"]) if self.primary
                          else (COL["card"], COL["hover"], COL["field"]))
        return mix(mix(base, hov, self.hv), prs, self.pv)

    def step(self):
        self.hv = approach(self.hv, self.hg, .3)
        self.pv = approach(self.pv, self.pg, .5)
        f = self.fill()
        self.cv.itemconfig(self.shape, fill=f, outline=f if self.primary else mix(COL["line"], COL["accent"], self.hv * .8))
        return self.hv != self.hg or self.pv != self.pg

    def draw(self):
        cv, x, y, w, h = self.cv, self.x, self.y, self.w, self.h
        fg = COL["muted"] if not self.enabled else ("#ffffff" if self.primary else COL["text"])
        tags = (self.tag, "page") + ((self.extra,) if self.extra else ())
        f = self.fill()
        self.shape = rrect(cv, x, y, x + w, y + h, 10 + int(4 * UI["t"]), fill=f,
                           outline=f if self.primary else COL["line"], tags=tags)
        if self.icon:
            draw_icon(cv, self.icon, x + h * .5, y + h / 2, h * .2, fg, tag=tags)
        cv.create_text(x + w / 2 + (h * .25 if self.icon else 0), y + h / 2, text=self.text, fill=fg,
                       font=(FONT, self.size, "bold"), tags=tags)


class HomeChip:
    """Плитка внизу стартового экрана (Discord, Telegram): значок, название и подпись, плавная подсветка."""

    def __init__(self, cv, x, y, w, h, icon, title, sub, command, extra="hc"):
        self.cv, self.command = cv, command
        self.tag = "chip%d" % id(self)
        self.hv = self.hg = 0.0
        tags = (self.tag, "page", extra)
        self.shape = rrect(cv, x, y, x + w, y + h, 12, fill=COL["panel"], outline=COL["line"], tags=tags)
        cv.create_oval(x + 12, y + h / 2 - 15, x + 42, y + h / 2 + 15, fill=COL["sel"], outline=COL["accent_d"], tags=tags)
        draw_icon(cv, icon, x + 27, y + h / 2, 8, COL["accent_l"], tag=tags)
        cv.create_text(x + 52, y + h / 2 - 8, anchor="w", text=title, fill=COL["text"], font=(FONT, 9, "bold"), tags=tags)
        cv.create_text(x + 52, y + h / 2 + 9, anchor="w", text=sub, fill=COL["muted"], font=(FONT, 8), tags=tags)
        cv.tag_bind(self.tag, "<Enter>", lambda e: self.go(hg=1.0))
        cv.tag_bind(self.tag, "<Leave>", lambda e: self.go(hg=0.0))
        cv.tag_bind(self.tag, "<ButtonRelease-1>", lambda e: self.command())

    def go(self, **kw):
        self.__dict__.update(kw)
        animate(self.cv, self, self.step)

    def step(self):
        self.hv = approach(self.hv, self.hg, .3)
        self.cv.itemconfig(self.shape, fill=mix(COL["panel"], COL["hover"], self.hv),
                           outline=mix(COL["line"], COL["accent"], self.hv * .8))
        return self.hv != self.hg


class CCheck:
    """Галочка с подписью: цвет и отметка плавно появляются."""

    def __init__(self, cv, x, y, text, var, command=None):
        self.cv, self.x, self.y, self.text, self.var = cv, x, y, text, var
        self.command = command
        self.tag = "chk%d" % id(self)
        self.v = 1.0 if var.get() else 0.0
        self.hv = self.hg = 0.0
        tags = (self.tag, "page")
        self.box = rrect(cv, x, y, x + 18, y + 18, 4, fill=COL["field"], outline=COL["off"], tags=tags)
        self.mark = cv.create_line(x + 4, y + 9, x + 8, y + 13, x + 14, y + 5, fill=COL["field"], width=2, tags=tags)
        cv.create_text(x + 28, y + 9, anchor="w", text=text, fill=COL["text"], font=(FONT, 10), tags=tags)
        self.apply()
        cv.tag_bind(self.tag, "<Button-1>", self.toggle)
        cv.tag_bind(self.tag, "<Enter>", lambda e: self.go(hg=1.0))
        cv.tag_bind(self.tag, "<Leave>", lambda e: self.go(hg=0.0))

    def go(self, **kw):
        self.__dict__.update(kw)
        animate(self.cv, self, self.step)

    def toggle(self, e=None):
        self.var.set(not self.var.get())
        self.go()
        if self.command:
            self.command()

    def apply(self):
        fill = mix(COL["field"], COL["accent"], self.v)
        self.cv.itemconfig(self.box, fill=fill, outline=mix(COL["off"], COL["accent_l"], max(self.v, self.hv * .7)))
        self.cv.itemconfig(self.mark, fill=mix(fill, "#ffffff", self.v))

    def step(self):
        goal = 1.0 if self.var.get() else 0.0
        self.v = approach(self.v, goal, .3)
        self.hv = approach(self.hv, self.hg, .3)
        self.apply()
        return self.v != goal or self.hv != self.hg


class CSlider:
    """Ползунок со значением от lo до hi: ручка плавно едет к выбранному месту."""

    def __init__(self, cv, x, y, w, lo, hi, var, on_change=None):
        self.cv, self.x, self.y, self.w, self.lo, self.hi = cv, x, y, w, lo, hi
        self.var, self.on_change = var, on_change
        self.tag = "sld%d" % id(self)
        tags = ("page", self.tag)
        self.trough = cv.create_rectangle(x, y - 6, x + w, y + 6, fill=COL["field"], outline=COL["line"], tags=tags)
        self.fill = cv.create_rectangle(x, y - 6, x, y + 6, fill=COL["accent"], outline="", tags=tags)
        self.knob = cv.create_oval(x - 9, y - 9, x + 9, y + 9, fill=COL["accent_l"], outline="", tags=tags)
        self.pos = self.goal()
        self.gr = self.gg = 0.0
        self.sync()
        cv.tag_bind(self.tag, "<ButtonPress-1>", self.press)
        cv.tag_bind(self.tag, "<B1-Motion>", self.on)
        cv.tag_bind(self.tag, "<ButtonRelease-1>", lambda e: self.go(gg=0.0))

    def goal(self):
        return (self.var.get() - self.lo) / (self.hi - self.lo)

    def go(self, **kw):
        self.__dict__.update(kw)
        animate(self.cv, self, self.step)

    def press(self, e):
        self.gg = 1.0
        self.on(e)

    def on(self, e):
        v = round(self.lo + (e.x - self.x) / self.w * (self.hi - self.lo))
        self.var.set(max(self.lo, min(self.hi, v)))
        if self.on_change:
            self.on_change(self.var.get())
        self.go()

    def step(self):
        self.pos = approach(self.pos, self.goal(), .28, .0008)
        self.gr = approach(self.gr, self.gg, .3)
        self.sync()
        return self.pos != self.goal() or self.gr != self.gg

    def sync(self):
        px = self.x + self.w * self.pos
        r = 9 + 3 * self.gr
        self.cv.coords(self.fill, self.x, self.y - 6, px, self.y + 6)
        self.cv.coords(self.knob, px - r, self.y - r, px + r, self.y + r)
        self.cv.itemconfig(self.knob, fill=mix(COL["accent_l"], "#ffffff", self.gr * .45))


class CSegment:
    """Переключатель из нескольких вариантов: подсветка плавно скользит (index=-1: ничего не выбрано)."""

    def __init__(self, cv, x, y, w, h, labels, index, command, actions=None):
        self.cv, self.x, self.y, self.w, self.h = cv, x, y, w, h
        self.command, self.n = command, len(labels)
        self.actions = actions or {}  # {номер сегмента: функция} — такой сегмент работает как кнопка-ссылка
        self.pos = self.goal = float(index)
        self.tag = "seg%d" % id(self)
        tags = (self.tag, "page")
        rrect(cv, x, y, x + w, y + h, 10, fill=COL["field"], outline=COL["line"], tags=tags)
        self.hl = rrect(cv, 0, 0, 1, 1, 8, fill=COL["accent"], outline="", tags=tags)
        self.texts = [cv.create_text(0, 0, text=t, font=(FONT, 10, "bold"), tags=tags) for t in labels]
        self.sync()
        cv.tag_bind(self.tag, "<ButtonRelease-1>", self.click)

    def click(self, e):
        i = max(0, min(self.n - 1, int((e.x - self.x) / (self.w / self.n))))
        if i in self.actions:
            self.actions[i]()
            return
        if i != round(self.goal):
            if self.goal < 0:  # раньше ничего не было выбрано: подсветка появляется сразу на месте
                self.pos = float(i)
            self.goal = float(i)
            animate(self.cv, self, self.step)
            self.command(i)

    def step(self):
        self.pos = approach(self.pos, self.goal, .3, .003)
        self.sync()
        return self.pos != self.goal

    def sync(self):
        sw = (self.w - 8) / self.n
        hx = self.x + 4 + self.pos * sw
        self.cv.coords(self.hl, *rrect_pts(hx, self.y + 4, hx + sw, self.y + self.h - 4, 8))
        self.cv.itemconfig(self.hl, state="hidden" if self.pos < -.5 else "normal")
        for i, t in enumerate(self.texts):
            self.cv.coords(t, self.x + 4 + sw * (i + .5), self.y + self.h / 2)
            self.cv.itemconfig(t, fill=mix(COL["muted"], "#ffffff", max(0.0, 1 - abs(self.pos - i))))


def make_entry(master, var, **kw):
    return tk.Entry(master, textvariable=var, bg=COL["field"], fg=COL["text"], insertbackground=COL["text"],
                    relief="flat", highlightthickness=1, highlightbackground=COL["line"],
                    highlightcolor=COL["accent"], font=(FONT, 11), **kw)


class Dropdown:
    """Свой выпадающий список: плавно раскрывается, ищет по набору текста и ставит зелёную галочку
    у пунктов, для которых checked(пункт) истинно (например, у установленных версий).
    meta(пункт) -> {"kind", "group", "tag", "tcol"} включает вкладки по видам (релизы, снапшоты, старые),
    заголовки групп и цветные метки у строк."""
    ROW, HEAD, CHIPS = 30, 30, 34
    TAB_DEFS = [("Релизы", {"release"}), ("Снапшоты", {"snapshot"}), ("Старые", {"old"})]

    def __init__(self, app, x, y, w, h, var, items, on_pick=None, checked=None, search=True, rows=7,
                 allow_custom=False, meta=None, prefer_up=False):
        self.app, self.cv = app, app.cv
        self.prefer_up = prefer_up  # по возможности открывать список вверх
        self.x, self.y, self.w, self.h = x, y, w, h
        self.var, self.on_pick, self.checked_fn, self.meta = var, on_pick, checked, meta
        self.items_fn = items if callable(items) else (lambda: list(items))
        self.search, self.rows, self.allow_custom = search, rows, allow_custom
        self.vrows, self.up = rows, False  # сколько строк реально видно и открывается ли список вверх
        self.tag = "dd%d" % id(self)
        self.alive, self.open = True, False
        self.hv = self.hg = self.ov = self.og = 0.0
        self.hcur = 0.0
        self.chk, self.items, self.view, self.disp, self.mcache = {}, [], [], [], {}
        self.tabs, self.tab, self.tpos, self.chip_h = [], 0, 0.0, -1
        self.filter = ""
        self.scroll = self.starget = 0.0
        self.hover = self.kb = -1
        self.hrow = {}
        self.pop = self.item = None
        self.t_open = self.t_pick = 0.0
        self.build_field()
        cv = self.cv
        cv.tag_bind(self.tag, "<Enter>", lambda e: self.go(hg=1.0))
        cv.tag_bind(self.tag, "<Leave>", lambda e: self.go(hg=0.0))
        cv.tag_bind(self.tag, "<ButtonRelease-1>", self.toggle)
        self.trace = var.trace_add("write", lambda *a: self.changed())
        app.dds.append(self)

    # ── поле ──
    def build_field(self):
        cv, x, y, w, h = self.cv, self.x, self.y, self.w, self.h
        tags = ("page", self.tag)
        self.f_box = rrect(cv, x, y, x + w, y + h, 8, fill=COL["field"], outline=COL["line"], tags=tags)
        self.f_txt = cv.create_text(x + 12, y + h / 2, anchor="w", text="", fill=COL["text"],
                                    font=(FONT, 11), tags=tags)
        self.f_ok = cv.create_oval(0, 0, 0, 0, fill=GREEN, outline="", state="hidden", tags=tags)
        self.f_tick = cv.create_line(0, 0, 1, 1, 2, 2, fill="#ffffff", width=2, state="hidden", tags=tags)
        self.f_chev = cv.create_line(0, 0, 1, 1, 2, 2, fill=COL["muted"], width=2, tags=tags)
        self.sync_field()

    def sync_field(self):
        if not self.alive:
            return
        cv, x, y, w, h = self.cv, self.x, self.y, self.w, self.h
        line = mix(mix(COL["line"], COL["accent"], self.hv * .8), COL["accent_l"], min(1.0, self.ov))
        cv.itemconfig(self.f_box, outline=line)
        val = self.var.get()
        cv.itemconfig(self.f_txt, text=short(val, max(5, int((w - 62) / 7.2))))
        if self.is_checked(val):
            k = ease((time.monotonic() - self.t_pick) / .3) if self.t_pick else 1.0
            place_check(cv, self.f_ok, self.f_tick, x + w - 42, y + h / 2, 7 * max(.25, k))
            cv.itemconfig(self.f_ok, state="normal")
            cv.itemconfig(self.f_tick, state="normal")
        else:
            cv.itemconfig(self.f_ok, state="hidden")
            cv.itemconfig(self.f_tick, state="hidden")
        cx, cy, s = x + w - 18, y + h / 2, 1 - 2 * self.ov
        cv.coords(self.f_chev, cx - 5, cy - 2 * s, cx, cy + 3 * s, cx + 5, cy - 2 * s)
        cv.itemconfig(self.f_chev, fill=mix(COL["muted"], COL["text"], max(self.hv, self.ov)))

    def is_checked(self, it):
        if self.checked_fn is None:
            return False
        if it not in self.chk:
            try:
                self.chk[it] = bool(self.checked_fn(it))
            except Exception:
                self.chk[it] = False
        return self.chk[it]

    def info(self, it):
        if self.meta is None:
            return {}
        if it not in self.mcache:
            try:
                self.mcache[it] = self.meta(it) or {}
            except Exception:
                self.mcache[it] = {}
        return self.mcache[it]

    def changed(self):
        self.t_pick = time.monotonic()
        self.chk.pop(self.var.get(), None)
        self.go()

    def refresh(self):
        """Перечитать галочки (например, после установки версии)."""
        self.chk.clear()
        self.go()

    # ── открытие и закрытие ──
    def go(self, **kw):
        self.__dict__.update(kw)
        animate(self.cv, self, self.step)

    def toggle(self, e=None):
        if self.open:
            self.close()
        else:
            self.open_pop()

    def build_tabs(self):
        """Вкладки по видам пунктов: показываем только те, где что-то есть."""
        self.tabs = []
        if self.meta is None:
            return
        kinds = {self.info(it).get("kind") for it in self.items}
        have = [(lab, ks) for lab, ks in self.TAB_DEFS if ks & kinds]
        if len(have) > 1:
            self.tabs = have + [("Все", None)]
        cur = self.info(self.var.get()).get("kind")
        self.tab = 0
        for i, (_, ks) in enumerate(self.tabs):
            if ks and cur in ks:
                self.tab = i
        self.tpos = float(self.tab)

    def open_pop(self):
        app = self.app
        if app.open_dd is not None and app.open_dd is not self:
            app.open_dd.close()
        if self.pop is not None:
            self.drop_pop()
        self.items = [str(v) for v in self.items_fn()]
        self.mcache = {}
        self.chk.clear()
        self.filter = ""
        self.build_tabs()
        self.hover = self.kb = -1
        self.hrow = {}
        self.rebuild()
        self.fit_rows()
        cur = self.var.get()
        idx = next((i for i, (k, v) in enumerate(self.disp) if k == "i" and v == cur), 0)
        self.scroll = self.starget = max(0.0, min(self.maxscroll(), (idx - 2) * self.ROW))
        self.pop = tk.Canvas(self.cv, width=self.w, height=1, bg=COL["field"], highlightthickness=1,
                             highlightbackground=COL["line"], highlightcolor=COL["line"], takefocus=1)
        self.item = self.cv.create_window(self.x, (self.y - 4) if self.up else (self.y + self.h + 4),
                                          anchor="sw" if self.up else "nw", window=self.pop,
                                          width=self.w, height=1, tags=("page", "ddpop"))
        app.page_widgets.append(self.pop)
        p = self.pop
        p.bind("<Motion>", self.pop_move)
        p.bind("<Leave>", lambda e: self.pop_leave())
        p.bind("<ButtonRelease-1>", self.pop_click)
        p.bind("<MouseWheel>", self.pop_wheel)
        p.bind("<Button-4>", self.pop_wheel)
        p.bind("<Button-5>", self.pop_wheel)
        p.bind("<Key>", self.key)
        self.open, self.og = True, 1.0
        self.t_open = time.monotonic()
        app.open_dd = self
        try:
            p.focus_set()
        except tk.TclError:
            pass
        self.go()

    def close(self):
        if not self.open:
            return
        self.open, self.og = False, 0.0
        self.hover = self.kb = -1
        if self.app.open_dd is self:
            self.app.open_dd = None
        self.go()

    def drop_pop(self):
        try:
            self.app.page_widgets.remove(self.pop)
        except ValueError:
            pass
        try:
            self.cv.delete(self.item)
            self.pop.destroy()
        except tk.TclError:
            pass
        self.pop = self.item = None

    def destroy(self):
        self.alive = False
        self.open = False
        if self.pop is not None:
            self.drop_pop()
        try:
            self.var.trace_remove("write", self.trace)
        except Exception:
            pass
        try:
            self.cv.delete(self.tag)
        except tk.TclError:
            pass
        if self in self.app.dds:
            self.app.dds.remove(self)
        if self.app.open_dd is self:
            self.app.open_dd = None

    def pick(self, it):
        self.var.set(it)
        self.close()
        if self.on_pick:
            self.on_pick(it)

    # ── размеры и данные ──
    def top(self):
        return (self.HEAD if self.search else 0) + (self.CHIPS if self.tabs else 0)

    def fit_rows(self):
        """Список не должен выходить за окно: если снизу тесно, открываем его вверх или показываем меньше строк
        (остальные пункты видны при прокрутке колесом мыши)."""
        top, extra = self.top(), 10
        below = BH - (self.y + self.h + 4) - 8
        above = self.y - 4 - 8
        want = max(1, min(len(self.disp), self.rows))
        rb, ra = int((below - top - extra) // self.ROW), int((above - top - extra) // self.ROW)
        if self.prefer_up and ra >= min(want, 2):
            self.up, self.vrows = True, max(2, min(self.rows, ra))
        elif rb >= want:
            self.up, self.vrows = False, self.rows
        elif ra > rb:
            self.up, self.vrows = True, max(2, min(self.rows, ra))
        else:
            self.up, self.vrows = False, max(2, min(self.rows, rb))

    def target_h(self):
        return self.top() + max(1, min(len(self.disp), self.vrows)) * self.ROW + 10

    def maxscroll(self):
        return max(0.0, (len(self.disp) - self.vrows) * self.ROW)

    def rebuild(self):
        """Список строк с учётом поиска и вкладки: пункты и заголовки групп."""
        f = self.filter.lower()
        ks = self.tabs[self.tab][1] if self.tabs else None
        self.view = [it for it in self.items
                     if (f in it.lower() if f else True) and (f or ks is None or self.info(it).get("kind") in ks)]
        self.disp, last = [], None
        for it in self.view:
            g = self.info(it).get("group")
            if g and g != last:
                self.disp.append(("h", g))
                last = g
            self.disp.append(("i", it))

    def refilter(self):
        self.rebuild()
        self.scroll = self.starget = 0.0
        self.hover = self.kb = -1
        self.hrow = {}
        self.go()

    def set_tab(self, i):
        if i != self.tab and 0 <= i < len(self.tabs):
            self.tab = i
            self.refilter()

    # ── события списка ──
    def row_at(self, y):
        if y < self.top():
            return -1
        i = int((y - self.top() - 4 + self.scroll) // self.ROW)
        return i if 0 <= i < len(self.disp) and self.disp[i][0] == "i" else -1

    def chip_at(self, e):
        if not self.tabs:
            return -1
        y0 = self.HEAD if self.search else 0
        if not y0 <= e.y < y0 + self.CHIPS:
            return -1
        cw = (self.w - 2 - 16) / len(self.tabs)
        return max(0, min(len(self.tabs) - 1, int((e.x - 8) // cw)))

    def set_hover(self, i):
        if i != self.hover:
            self.hover, self.kb = i, -1
            self.go()

    def pop_move(self, e):
        c = self.chip_at(e)
        if c != self.chip_h:
            self.chip_h = c
            self.go()
        self.set_hover(self.row_at(e.y))

    def pop_leave(self):
        self.chip_h = -1
        self.set_hover(-1)

    def pop_click(self, e):
        c = self.chip_at(e)
        if c >= 0:
            self.set_tab(c)
            return
        i = self.row_at(e.y)
        if i >= 0:
            self.pick(self.disp[i][1])

    def pop_wheel(self, e):
        if getattr(e, "num", 0) in (4, 5):
            step = -1 if e.num == 4 else 1
        else:
            step = -e.delta / 120 if abs(e.delta) >= 120 else (-0.4 if e.delta > 0 else 0.4)
        self.starget = max(0.0, min(self.maxscroll(), self.starget + step * self.ROW * 1.5))
        self.go()

    def key(self, e):
        ks = e.keysym
        if ks == "Escape":
            self.close()
        elif ks in ("Return", "KP_Enter"):
            if 0 <= self.kb < len(self.disp) and self.disp[self.kb][0] == "i":
                self.pick(self.disp[self.kb][1])
            elif self.filter and self.view:
                self.pick(self.view[0])
            elif self.filter and self.allow_custom:
                self.pick(self.filter.strip())
        elif ks in ("Down", "Up") and self.disp:
            d = 1 if ks == "Down" else -1
            i = self.kb if self.kb >= 0 else (-1 if d > 0 else len(self.disp))
            while True:
                i += d
                if i < 0 or i >= len(self.disp):
                    i = None
                    break
                if self.disp[i][0] == "i":
                    break
            if i is not None:
                self.kb = i
                if self.kb * self.ROW < self.starget:
                    self.starget = self.kb * self.ROW
                elif (self.kb + 1) * self.ROW > self.starget + self.vrows * self.ROW:
                    self.starget = (self.kb + 1) * self.ROW - self.vrows * self.ROW
                self.go()
        elif ks in ("Left", "Right") and self.tabs and not self.filter:
            self.set_tab(self.tab + (1 if ks == "Right" else -1))
        elif ks == "BackSpace":
            if self.filter:
                self.filter = self.filter[:-1]
                self.refilter()
        elif self.search and e.char and e.char.isprintable() and e.char not in "\r\n\t":
            self.filter += e.char
            self.refilter()
        return "break"

    # ── анимация ──
    def step(self):
        if not self.alive:
            return False
        now = time.monotonic()
        again = False
        self.hv = approach(self.hv, self.hg, .3)
        self.ov = approach(self.ov, self.og, .25)
        goal_h = self.target_h() if self.open else 0.0
        self.hcur = approach(self.hcur, goal_h, .3, .6)
        self.tpos = approach(self.tpos, float(self.tab), .3, .01)
        if self.pop is not None:
            self.starget = max(0.0, min(self.maxscroll(), self.starget))
            d = self.starget - self.scroll
            self.scroll = self.starget if abs(d) < .4 else self.scroll + d * .25
            for i in set(self.hrow) | {self.hover, self.kb}:
                if i < 0:
                    continue
                goal = 1.0 if i in (self.hover, self.kb) else 0.0
                v = approach(self.hrow.get(i, 0.0), goal, .35)
                if goal == 0.0 and v == 0.0:
                    self.hrow.pop(i, None)
                else:
                    self.hrow[i] = v
                again = again or v != goal
            try:
                self.cv.itemconfig(self.item, height=max(1, int(round(self.hcur))))
                self.cv.tag_raise(self.item)
                self.draw_pop(now)
            except tk.TclError:
                self.pop = self.item = None
            if self.pop is not None and not self.open and self.hcur <= .6:
                self.drop_pop()
        self.sync_field()
        return (again or self.hv != self.hg or self.ov != self.og or self.hcur != goal_h
                or self.scroll != self.starget or self.tpos != self.tab
                or (self.t_pick and now - self.t_pick < .35)
                or (self.pop is not None and now - self.t_open < .3))

    def draw_pop(self, now):
        c = self.pop
        c.delete("all")
        w, top, n = self.w - 2, self.top(), len(self.disp)
        vis = max(1, min(n, self.vrows)) * self.ROW
        c.configure(bg=COL["field"], highlightbackground=mix(COL["line"], COL["accent"], .55),
                    highlightcolor=mix(COL["line"], COL["accent"], .55))
        cur = self.var.get()
        sb = 8 if n > self.vrows else 0
        t = now - self.t_open
        if n == 0:
            c.create_text(16, top + self.ROW / 2 + 4, anchor="w", text="Ничего не найдено", fill=COL["muted"],
                          font=(FONT, 10))
        for i, (kind, val) in enumerate(self.disp):
            ry = top + 4 + i * self.ROW - self.scroll
            if ry + self.ROW < top or ry > top + vis + 6:
                continue
            al = ease((t - min(i, 8) * .025) / .22)
            if kind == "h":  # заголовок группы
                fg = mix(COL["field"], COL["muted"], al)
                c.create_text(16, ry + self.ROW / 2 + 5, anchor="w", text=val, fill=fg, font=(FONT, 8, "bold"))
                c.create_line(16 + len(tr(val)) * 6.4 + 12, ry + self.ROW / 2 + 5, w - 14 - sb, ry + self.ROW / 2 + 5,
                              fill=mix(COL["field"], COL["line"], al))
                continue
            hv, sel = self.hrow.get(i, 0.0), val == cur
            bg = mix(COL["field"], COL["hover"], hv)
            if sel:
                bg = mix(bg, COL["sel"], .6)
            if hv > .01 or sel:
                rrect(c, 6, ry + 1, w - 6 - sb, ry + self.ROW - 1, 6, fill=mix(COL["field"], bg, al), outline="")
            c.create_text(16 + (1 - al) * 12, ry + self.ROW / 2, anchor="w", text=val,
                          fill=mix(COL["field"], COL["accent_l"] if sel else COL["text"], al),
                          font=(FONT, 10, "bold" if sel else "normal"))
            right = w - 22 - sb
            if self.is_checked(val):
                draw_check(c, right, ry + self.ROW / 2, 7 * max(.3, al))
                right -= 20
            m = self.info(val)
            if m.get("tag"):
                c.create_text(right, ry + self.ROW / 2, anchor="e", text=m["tag"],
                              fill=mix(COL["field"], m.get("tcol") or COL["muted"], al), font=(FONT, 8, "bold"))
        if top:
            c.create_rectangle(0, 0, w, top, fill=COL["field"], outline="")
            if self.search:
                if self.filter:
                    c.create_text(14, self.HEAD / 2, anchor="w", text=self.filter + "▏", fill=COL["accent_l"],
                                  font=(FONT, 10, "bold"))
                else:
                    c.create_text(14, self.HEAD / 2, anchor="w", text="Введи, чтобы найти…", fill=COL["muted"],
                                  font=(FONT, 9))
                c.create_line(8, self.HEAD - 1, w - 8, self.HEAD - 1, fill=COL["line"])
            if self.tabs:
                y0 = self.HEAD if self.search else 0
                cw = (w - 16) / len(self.tabs)
                hx = 8 + self.tpos * cw
                rrect(c, hx + 2, y0 + 4, hx + cw - 2, y0 + self.CHIPS - 6, 8, fill=COL["sel"], outline="")
                for i, (lab, _) in enumerate(self.tabs):
                    sel = abs(self.tpos - i) < .5
                    col = COL["accent_l"] if sel else (COL["text"] if self.chip_h == i else COL["muted"])
                    c.create_text(8 + cw * (i + .5), y0 + (self.CHIPS - 2) / 2, text=lab, fill=col,
                                  font=(FONT, 9, "bold"))
                c.create_line(8, y0 + self.CHIPS - 1, w - 8, y0 + self.CHIPS - 1, fill=COL["line"])
        mx = self.maxscroll()
        if mx > 0:
            th = max(24, vis * vis / (mx + vis))
            ty = top + 4 + (vis - th - 8) * (self.scroll / mx)
            rrect(c, w - 7, ty, w - 3, ty + th, 2, fill=COL["line"], outline="")


class CChoice:
    """Карточка-вариант (тема, фон): плавное наведение, выбор с галочкой. Превью рисует функция preview."""

    def __init__(self, cv, x, y, w, h, label, preview, selected, command, group):
        self.cv, self.x, self.y, self.w, self.h = cv, x, y, w, h
        self.preview, self.selected, self.command, self.group = preview, selected, command, group
        self.tag = "ch%d" % id(self)
        self.pv = "pv" + self.tag
        self.sv = 1.0 if selected() else 0.0
        self.hv = self.hg = 0.0
        tags = ("page", self.tag)
        self.box = rrect(cv, x, y, x + w, y + h, 10, fill=COL["card"], outline=COL["line"], tags=tags)
        self.draw_preview()
        self.lbl = cv.create_text(x + w / 2, y + h - 10, text=label, fill=COL["muted"], font=(FONT, 8, "bold"),
                                  tags=tags)
        self.ok = cv.create_oval(0, 0, 0, 0, fill=GREEN, outline="", state="hidden", tags=tags)
        self.tick = cv.create_line(0, 0, 1, 1, 2, 2, fill="#ffffff", width=2, state="hidden", tags=tags)
        group.append(self)
        self.sync()
        cv.tag_bind(self.tag, "<Enter>", lambda e: self.go(hg=1.0))
        cv.tag_bind(self.tag, "<Leave>", lambda e: self.go(hg=0.0))
        cv.tag_bind(self.tag, "<ButtonRelease-1>", self.click)

    def draw_preview(self):
        self.cv.delete(self.pv)
        self.preview(self.cv, self.x + 3, self.y + 3, self.x + self.w - 3, self.y + self.h - 20,
                     ("page", self.tag, self.pv, "keep"))

    def refresh_preview(self):
        self.draw_preview()
        for it in (self.lbl, self.ok, self.tick):
            self.cv.tag_raise(it)

    def go(self, **kw):
        self.__dict__.update(kw)
        animate(self.cv, self, self.step)

    def click(self, e=None):
        self.command()
        for g in self.group:
            g.go()

    def step(self):
        self.hv = approach(self.hv, self.hg, .3)
        goal = 1.0 if self.selected() else 0.0
        self.sv = approach(self.sv, goal, .25)
        self.sync()
        return self.hv != self.hg or self.sv != goal

    def sync(self):
        cv, e = self.cv, self.sv
        cv.itemconfig(self.box, outline=mix(COL["line"], COL["accent_l"], max(e, self.hv * .6)),
                      width=2 if e > .5 else 1)
        cv.itemconfig(self.lbl, fill=mix(COL["muted"], COL["text"], max(e, self.hv)))
        if e > .02:
            place_check(cv, self.ok, self.tick, self.x + self.w - 15, self.y + 15, 9 * ease(e))
            cv.itemconfig(self.ok, state="normal")
            cv.itemconfig(self.tick, state="normal")
        else:
            cv.itemconfig(self.ok, state="hidden")
            cv.itemconfig(self.tick, state="hidden")


def rgbh(t):
    return "#%02x%02x%02x" % tuple(int(max(0, min(255, v))) for v in t)


def prev_theme(c, x1, y1, x2, y2, tags, th):
    """Мини-превью темы: боковая панель, карточка и кнопка."""
    col = th["col"]
    c.create_rectangle(x1, y1, x2, y2, fill=col["bg"], outline="", tags=tags)
    c.create_rectangle(x1, y1, x1 + 14, y2, fill=col["panel"], outline="", tags=tags)
    c.create_rectangle(x1, y1 + 6, x1 + 2, y1 + 16, fill=col["accent"], outline="", tags=tags)
    c.create_rectangle(x1 + 20, y1 + 5, x2 - 6, y2 - 5, fill=col["card"], outline=col["line"], tags=tags)
    c.create_rectangle(x1 + 26, y1 + 10, x1 + 60, y1 + 17, fill=col["accent"], outline="", tags=tags)
    c.create_rectangle(x1 + 26, y1 + 22, x2 - 14, y1 + 25, fill=col["muted"], outline="", tags=tags)
    if th.get("snow"):  # у новогодней темы на превью лежит снег
        for fx, fy in ((.08, .30), (.30, .85), (.52, .15), (.72, .75), (.90, .30), (.20, .62), (.62, .50)):
            px, py = x1 + fx * (x2 - x1), y1 + fy * (y2 - y1)
            c.create_oval(px - 1.3, py - 1.3, px + 1.3, py + 1.3, fill="#dcecff", outline="", tags=tags)


def prev_lang(c, x1, y1, x2, y2, tags, kind):
    """Превью карточки языка: название крупно и пометка про статус."""
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    if kind == "java":
        c.create_rectangle(x1, y1, x2, y2, fill="#1f1a14", outline="", tags=tags)
        c.create_text(cx, cy - 4, text="Java", fill="#f0a24a", font=(FONT, 30, "bold"), tags=tags)
        c.create_text(cx, y2 - 14, text="по умолчанию", fill="#a39494", font=(FONT, 9), tags=tags)
    else:
        c.create_rectangle(x1, y1, x2, y2, fill="#1c1412", outline="", tags=tags)
        c.create_text(cx, cy - 4, text="Rust", fill="#d9683a", font=(FONT, 30, "bold"), tags=tags)
        c.create_rectangle(x1 + 8, y1 + 8, x1 + 74, y1 + 26, fill="#3a2a2a", outline="", tags=tags)
        c.create_text(x1 + 41, y1 + 17, text="СКОРО", fill="#e0a43a", font=(FONT, 8, "bold"), tags=tags)


def prev_bg(c, x1, y1, x2, y2, tags, kind, th, thumb=None):
    """Мини-превью фона в цветах текущей темы."""
    w, h = x2 - x1, y2 - y1
    if kind == "claws":
        c.create_rectangle(x1, y1, x2, y2, fill=rgbh(th["bgc"]), outline="", tags=tags)
        for ax, bx, wd in ((.62, .22, 7), (.86, .52, 5)):
            c.create_line(x1 + ax * w, y1, x1 + bx * w, y2, fill=rgbh(th["glow"]), width=wd + 5, tags=tags)
            c.create_line(x1 + ax * w, y1, x1 + bx * w, y2, fill=rgbh(th["core"]), width=max(1, wd // 2),
                          tags=tags)
    elif kind in GRADS:
        a, b = tone(GRADS[kind][0], th), tone(GRADS[kind][1], th)
        n = 10
        for i in range(n):
            t = i / (n - 1)
            col = rgbh(tuple(a[k] + (b[k] - a[k]) * t for k in range(3)))
            c.create_rectangle(x1, y1 + h * i / n, x2, y1 + h * (i + 1) / n + 1, fill=col, outline="", tags=tags)
    elif kind == "stars":
        c.create_rectangle(x1, y1, x2, y2, fill=rgbh(tone((8, 10, 30), th)), outline="", tags=tags)
        rnd = random.Random(5)
        star = "#6e608c" if th["light"] else "#ffffff"
        for _ in range(16):
            sx, sy = x1 + 3 + rnd.random() * (w - 6), y1 + 3 + rnd.random() * (h - 6)
            c.create_oval(sx - 1, sy - 1, sx + 1, sy + 1, fill=star, outline="", tags=tags)
    elif kind == "grid":
        c.create_rectangle(x1, y1, x2, y2, fill=rgbh(th["bgc"]), outline="", tags=tags)
        line = rgbh(tuple(th["bgc"][k] + (th["core"][k] - th["bgc"][k]) * .22 for k in range(3)))
        for gx in range(int(x1) + 8, int(x2), 12):
            c.create_line(gx, y1, gx, y2, fill=line, tags=tags)
        for gy in range(int(y1) + 8, int(y2), 12):
            c.create_line(x1, gy, x2, gy, fill=line, tags=tags)
    elif kind == "custom":
        if thumb is not None:
            c.create_image(x1, y1, anchor="nw", image=thumb, tags=tags)
        else:
            c.create_rectangle(x1, y1, x2, y2, fill=COL["field"], outline=COL["line"], dash=(3, 3), tags=tags)
            c.create_text((x1 + x2) / 2, (y1 + y2) / 2, text="＋", fill=COL["muted"], font=(FONT, 16, "bold"),
                          tags=tags)
    else:
        c.create_rectangle(x1, y1, x2, y2, fill=rgbh(th["bgc"]), outline="", tags=tags)


class AccountList(tk.Canvas):
    """Список аккаунтов: строки плавно подсвечиваются, выбор и удаление."""
    ROW = 52

    def __init__(self, app, w, h):
        super().__init__(app.cv, width=w, height=h, bg=COL["field"], highlightthickness=0)
        self.app, self.w, self.h = app, w, h
        self.hv, self.sv, self.xv = {}, {}, {}
        self.scroll = self.target = 0.0
        self.mouse = None
        self.t0 = time.monotonic()
        for a in app.accs():
            self.sv[a["id"]] = 1.0 if a["id"] == app.cfg["active"] else 0.0
        self.bind("<Motion>", lambda e: self.moved((e.x, e.y)))
        self.bind("<Leave>", lambda e: self.moved(None))
        self.bind("<MouseWheel>", self.wheel)
        self.bind("<Button-4>", self.wheel)
        self.bind("<Button-5>", self.wheel)
        self.bind("<ButtonRelease-1>", self.click)
        self.kick()

    def kick(self):
        animate(self, self, self.step)

    def moved(self, m):
        self.mouse = m
        self.kick()

    def maxscroll(self):
        return max(0.0, len(self.app.accs()) * self.ROW + 8 - self.h)

    def wheel(self, e):
        if getattr(e, "num", 0) in (4, 5):
            step = -1 if e.num == 4 else 1
        else:
            step = -e.delta / 120 if abs(e.delta) >= 120 else (-0.4 if e.delta > 0 else 0.4)
        self.target = max(0.0, min(self.maxscroll(), self.target + step * self.ROW))
        self.kick()

    def hit(self):
        if not self.mouse:
            return -1, None
        x, y = self.mouse
        i = int((y + self.scroll - 4) // self.ROW)
        if not 0 <= i < len(self.app.accs()):
            return -1, None
        return i, ("x" if x >= self.w - 44 else "row")

    def click(self, e):
        self.mouse = (e.x, e.y)
        i, zone = self.hit()
        if i < 0:
            return
        aid = self.app.accs()[i]["id"]
        if zone == "x":
            self.app.remove_account(aid)
        else:
            self.app.pick_account(aid)

    def step(self):
        accs = self.app.accs()
        i_hit, zone = self.hit()
        again = False
        for i, a in enumerate(accs):
            aid = a["id"]
            for d, goal in ((self.hv, 1.0 if i == i_hit else 0.0),
                            (self.sv, 1.0 if aid == self.app.cfg["active"] else 0.0),
                            (self.xv, 1.0 if i == i_hit and zone == "x" else 0.0)):
                new = approach(d.get(aid, 0.0), goal, .3)
                d[aid] = new
                again = again or new != goal
        self.target = max(0.0, min(self.maxscroll(), self.target))
        d = self.target - self.scroll
        self.scroll = self.target if abs(d) < .4 else self.scroll + d * .25
        again = again or self.scroll != self.target
        self.configure(cursor="hand2" if i_hit >= 0 else "")
        self.redraw()
        return again or time.monotonic() - self.t0 < .6

    def redraw(self):
        self.delete("all")
        now = time.monotonic() - self.t0
        accs = self.app.accs()
        R = self.ROW
        for i, a in enumerate(accs):
            aid = a["id"]
            y = 4 + i * R - self.scroll
            if y > self.h or y + R < 0:
                continue
            al = ease((now - i * .06) / .35)
            dx = (1 - al) * 30

            def fade(col, al=al):
                return mix(COL["field"], col, al)
            hv, sv, xv = self.hv.get(aid, 0.0), self.sv.get(aid, 0.0), self.xv.get(aid, 0.0)
            bg = mix(mix(COL["card"], COL["hover"], hv), COL["sel"], sv * .45)
            hh = R - 6
            rrect(self, 4 + dx, y, self.w - 10 + dx, y + hh, 8, fill=fade(bg),
                  outline=fade(mix(COL["line"], COL["accent"], max(sv, hv * .5))))
            ax, ay = 14 + dx, y + hh / 2 - 16
            head = self.app.skin_head(a["name"]) if a["type"] == "ely" else None
            if head:
                self.create_image(ax, ay, anchor="nw", image=head)
            else:
                rrect(self, ax, ay, ax + 32, ay + 32, 5, fill=fade(COL["accent"]), outline="")
                self.create_text(ax + 16, ay + 16, text=a["name"][:1].upper(), fill=fade("#ffffff"),
                                 font=(FONT, 13, "bold"))
            self.create_text(ax + 44, y + hh / 2 - 9, anchor="w", text=short(a["name"], 16),
                             fill=fade(COL["text"]), font=(FONT, 11, "bold"))
            self.create_text(ax + 44, y + hh / 2 + 10, anchor="w", font=(FONT, 8),
                             text="Ely.by · скин" if a["type"] == "ely" else "Офлайн",
                             fill=fade(COL["accent_l"] if a["type"] == "ely" else COL["muted"]))
            if sv > .05:
                self.create_text(self.w - 52 + dx, y + hh / 2, anchor="e", text="выбран", font=(FONT, 8, "bold"),
                                 fill=fade(mix(bg, COL["accent_l"], sv)))
            cx, cy = self.w - 28 + dx, y + hh / 2
            self.create_oval(cx - 11, cy - 11, cx + 11, cy + 11, fill=fade(mix(bg, COL["accent"], xv)), outline="")
            c = fade(mix(COL["muted"], "#ffffff", xv))
            self.create_line(cx - 4, cy - 4, cx + 4, cy + 4, fill=c, width=2)
            self.create_line(cx - 4, cy + 4, cx + 4, cy - 4, fill=c, width=2)
        mx = self.maxscroll()
        if mx > 0:
            th = max(30, self.h * self.h / (mx + self.h))
            ty = (self.h - th) * (self.scroll / mx)
            rrect(self, self.w - 7, ty + 2, self.w - 3, ty + th - 2, 2, fill=COL["line"], outline="")


# ───────────────────────── список установленных модов ─────────────────────────
_MC_FULL = re.compile(r"^1\.(?:[89]|[12]\d)(?:\.\d+)?$")
_MC_FIND = re.compile(r"(?<![\d.])1\.(?:[89]|[12]\d)(?:\.\d+)?(?!\d)")
_LOADER_WORDS = ("neoforge", "quilt", "fabric", "forge")


def parse_mod(fn):
    """Из имени файла вида «sodium-fabric-0.6.0+mc1.21.11.jar» достаёт название, версию мода, версию игры и загрузчик."""
    base = fn[:-4] if fn.lower().endswith(".jar") else fn
    low = base.lower()
    loader = next((w for w in _LOADER_WORDS if w in low), "")
    m = _MC_FIND.search(base)
    mc = m.group(0) if m else ""
    clean = re.sub(r"\s*[\(\[][^)\]]*[\)\]]", "", base).strip(" -_") or base
    parts = clean.split("-")
    name_parts, i = [], 0
    while i < len(parts):
        pl = parts[i].lower()
        if i > 0 and (re.match(r"^v?\d", pl) or pl.split("+")[0] in _LOADER_WORDS or re.match(r"^mc\d", pl)):
            break
        name_parts.append(parts[i])
        i += 1
    title = " ".join(name_parts).replace("_", " ").strip() or base
    title = title[:1].upper() + title[1:]
    ver = ""
    for t in re.split(r"[-+]", "-".join(parts[i:])):
        tl = t.lower()
        if not t or tl in _LOADER_WORDS or re.match(r"^mc\d", tl) or _MC_FULL.match(t):
            continue
        if re.match(r"^v?\d", tl):
            ver = t.lstrip("vV")
            break
    bits = (["v" + ver] if ver else []) + (["MC " + mc] if mc else [])
    letter = next((ch for ch in title if ch.isalnum()), "?").upper()
    color = LETTER_COLORS[sum(map(ord, title)) % len(LETTER_COLORS)]
    return {"title": title, "sub": " · ".join(bits) or "Файл .jar", "loader": loader.capitalize(),
            "letter": letter, "color": color}


def fmt_size(n):
    return f"{n / 1048576:.1f} MB" if n >= 1048576 else f"{max(1, round(n / 1024))} KB"


class ModList(tk.Canvas):
    """Список модов: карточки с буквой, названием и версией, выбор кликом, корзина при наведении, плавная прокрутка."""
    ROW, TOP, HEAD = 42, 38, 34

    def __init__(self, app, w, h, kind="mod"):
        super().__init__(app.cv, width=w, height=h, bg=COL["field"], highlightthickness=0)
        self.app, self.w, self.h = app, w, h
        self.kind = kind  # "mod" — моды, "pack" — ресурспаки (.zip и папки)
        self.items, self.sel = [], set()
        self.hv, self.sv, self.xv, self.uv = {}, {}, {}, {}
        self.lv = 0.0
        self.scroll = self.target = 0.0
        self.mouse = None
        self.t0 = time.monotonic()
        self.refresh()
        self.bind("<Motion>", lambda e: self.moved((e.x, e.y)))
        self.bind("<Leave>", lambda e: self.moved(None))
        self.bind("<MouseWheel>", self.wheel)
        self.bind("<Button-4>", self.wheel)
        self.bind("<Button-5>", self.wheel)
        self.bind("<ButtonRelease-1>", self.click)

    def refresh(self):
        items = []
        try:
            if self.kind == "pack":
                items = self.scan_packs()
            elif MODS_DIR.exists():
                for f in sorted(MODS_DIR.glob("*.jar"), key=lambda p: p.name.lower()):
                    try:
                        size = f.stat().st_size
                    except OSError:
                        size = 0
                    items.append(dict(parse_mod(f.name), file=f.name, size=size))
        except OSError:
            pass
        self.items = items
        names = {it["file"] for it in items}
        self.sel &= names
        for d in (self.hv, self.sv, self.xv, self.uv):
            for k in [k for k in d if k not in names]:
                del d[k]
        self.target = max(0.0, min(self.maxscroll(), self.target))
        self.scroll = min(self.scroll, self.maxscroll())
        self.kick()

    def scan_packs(self):
        out = []
        if not RP_DIR.exists():
            return out
        for f in sorted(RP_DIR.iterdir(), key=lambda p: p.name.lower()):
            isdir = f.is_dir()
            if not isdir and f.suffix.lower() != ".zip":
                continue
            try:
                size = 0 if isdir else f.stat().st_size
            except OSError:
                size = 0
            title = re.sub(r"_+", " ", f.name if isdir else f.stem).strip() or f.name
            letter = next((ch for ch in title if ch.isalnum()), "?").upper()
            color = LETTER_COLORS[sum(map(ord, f.name)) % len(LETTER_COLORS)]
            out.append(dict(title=title, sub="Папка" if isdir else "Ресурспак · zip", file=f.name, size=size,
                            letter=letter, color=color, loader=""))
        return out

    def selected_names(self):
        return [it["file"] for it in self.items if it["file"] in self.sel]

    def kick(self):
        animate(self, self, self.step)

    def moved(self, m):
        self.mouse = m
        self.kick()

    def maxscroll(self):
        return max(0.0, len(self.items) * self.ROW + 4 - (self.h - self.TOP))

    def wheel(self, e):
        if getattr(e, "num", 0) in (4, 5):
            step = -1 if e.num == 4 else 1
        else:
            step = -e.delta / 120 if abs(e.delta) >= 120 else (-0.4 if e.delta > 0 else 0.4)
        self.target = max(0.0, min(self.maxscroll(), self.target + step * self.ROW))
        self.kick()

    def hit(self):
        if not self.mouse:
            return -1, None
        x, y = self.mouse
        if y < self.HEAD:
            return -1, ("all" if self.items and x >= self.w - 150 else None)
        i = int((y + self.scroll - self.TOP) // self.ROW)
        if not 0 <= i < len(self.items):
            return -1, None
        if x >= self.w - 40:
            return i, "x"
        if (self.kind == "mod" and self.w - 134 <= x < self.w - 46
                and self.app.upd_state.get(self.items[i]["file"]) == "update"):
            return i, "upd"
        return i, "row"

    def click(self, e):
        self.mouse = (e.x, e.y)
        i, zone = self.hit()
        if zone == "all":
            self.sel = set() if len(self.sel) == len(self.items) else {it["file"] for it in self.items}
        elif i >= 0:
            name = self.items[i]["file"]
            if zone == "x":
                (self.app.delete_packs if self.kind == "pack" else self.app.delete_mods)([name])
                return
            if zone == "upd":
                self.app.update_one(name)
                return
            self.sel.symmetric_difference_update({name})
        self.kick()

    def step(self):
        i_hit, zone = self.hit()
        again = False
        for i, it in enumerate(self.items):
            n = it["file"]
            for d, goal in ((self.hv, 1.0 if i == i_hit else 0.0),
                            (self.sv, 1.0 if n in self.sel else 0.0),
                            (self.xv, 1.0 if i == i_hit and zone == "x" else 0.0),
                            (self.uv, 1.0 if i == i_hit and zone == "upd" else 0.0)):
                new = approach(d.get(n, 1.0 if (d is self.sv and n in self.sel) else 0.0), goal, .3)
                d[n] = new
                again = again or new != goal
        lg = 1.0 if zone == "all" else 0.0
        self.lv = approach(self.lv, lg, .3)
        again = again or self.lv != lg
        self.target = max(0.0, min(self.maxscroll(), self.target))
        d = self.target - self.scroll
        self.scroll = self.target if abs(d) < .4 else self.scroll + d * .25
        again = again or self.scroll != self.target
        self.configure(cursor="hand2" if (i_hit >= 0 or zone == "all") else "")
        self.redraw()
        spin = self.app.upd_checking or "busy" in self.app.upd_state.values()  # крутится спиннер
        return again or spin or time.monotonic() - self.t0 < .7

    def redraw(self):
        self.delete("all")
        w, h, R = self.w, self.h, self.ROW
        pk = self.kind == "pack"
        if not self.items:
            cx, cy = w / 2, h / 2
            draw_icon(self, "bedrock" if pk else "mods", cx, cy - 36, 20, COL["off"])
            self.create_text(cx, cy + 2, text="Папка ресурспаков пуста" if pk else "Папка модов пуста",
                             fill=COL["text"], font=(FONT, 12, "bold"))
            self.create_text(cx, cy + 26, text=("Нажми «Добавить» или найди ресурспаки во вкладке Modrinth" if pk
                                                else "Нажми «Добавить» или найди моды во вкладке Modrinth"),
                             fill=COL["muted"], font=(FONT, 9))
            return
        now = time.monotonic() - self.t0
        hh = R - 4
        for i, it in enumerate(self.items):
            n = it["file"]
            y = self.TOP + i * R - self.scroll
            if y > h or y + hh < self.HEAD:
                continue
            al = ease((now - min(i, 8) * .04) / .3)
            dx = (1 - al) * 24

            def fade(col, al=al):
                return mix(COL["field"], col, al)
            hv, sv, xv = self.hv.get(n, 0.0), self.sv.get(n, 0.0), self.xv.get(n, 0.0)
            bg = mix(mix(COL["card"], COL["hover"], hv), COL["sel"], sv * .45)
            rrect(self, 4 + dx, y, w - 10 + dx, y + hh, 8, fill=fade(bg),
                  outline=fade(mix(COL["line"], COL["accent"], max(sv, hv * .5))))
            cy = y + hh / 2
            bx = 14 + dx
            boxf = mix(COL["field"], COL["accent"], sv)
            rrect(self, bx, cy - 9, bx + 18, cy + 9, 4, fill=fade(boxf),
                  outline=fade(mix(COL["off"], COL["accent_l"], max(sv, hv * .7))))
            if sv > .05:
                self.create_line(bx + 4, cy, bx + 8, cy + 4, bx + 14, cy - 4, fill=fade(mix(boxf, "#ffffff", sv)), width=2)
            tx = bx + 30
            rrect(self, tx, cy - 14, tx + 28, cy + 14, 7, fill=fade(it["color"]), outline="")
            self.create_text(tx + 14, cy, text=it["letter"], fill=fade("#ffffff"), font=(FONT, 12, "bold"))
            nx = tx + 40
            self.create_text(nx, cy - 8, anchor="w", text=short(it["title"], 36), fill=fade(COL["text"]),
                             font=(FONT, 10, "bold"))
            self.create_text(nx, cy + 9, anchor="w", text=it["sub"], fill=fade(COL["muted"]), font=(FONT, 8))
            st = self.app.upd_state.get(n, "wait" if self.app.upd_checking else "none")
            uv = self.uv.get(n, 0.0)
            right = (w - 60 if pk else w - 148) + dx
            self.create_text(right, cy, anchor="e", text=fmt_size(it["size"]) if it["size"] else "", fill=fade(COL["muted"]),
                             font=(FONT, 9))
            if it["loader"]:
                cw = 7 * len(it["loader"]) + 16
                x2 = right - 58
                rrect(self, x2 - cw, cy - 9, x2, cy + 9, 9, fill="",
                      outline=fade(mix(COL["line"], COL["accent_l"], .55)))
                self.create_text(x2 - cw / 2, cy, text=it["loader"], fill=fade(COL["accent_l"]), font=(FONT, 8, "bold"))
            # состояние обновления: зелёная галочка, синяя кнопка «Обновить», серый кружок
            px1, px2 = w - 134 + dx, w - 46 + dx
            if pk:
                pass
            elif st == "update":
                rrect(self, px1, cy - 11, px2, cy + 11, 8, fill=fade(mix(mix(bg, BLUE, .22), BLUE, uv * .75)),
                      outline=fade(mix(BLUE, "#ffffff", uv * .3)))
                fg = fade(mix(BLUE, "#ffffff", uv))
                ax = px1 + 15
                self.create_line(ax, cy + 4, ax, cy - 4, fill=fg, width=2)
                self.create_line(ax - 3.5, cy - 1, ax, cy - 4.5, ax + 3.5, cy - 1, fill=fg, width=2)
                self.create_text(px1 + 52, cy, text="Обновить", fill=fg, font=(FONT, 9, "bold"))
            elif st == "busy":
                rrect(self, px1, cy - 11, px2, cy + 11, 8, fill=fade(mix(bg, COL["accent"], .25)),
                      outline=fade(mix(bg, COL["accent"], .25)))
                sx = px1 + 15
                self.create_oval(sx - 6, cy - 6, sx + 6, cy + 6, outline=fade(COL["line"]), width=2)
                self.create_arc(sx - 6, cy - 6, sx + 6, cy + 6, start=(-time.monotonic() * 320) % 360, extent=110,
                                style="arc", outline=fade(COL["accent_l"]), width=2)
                self.create_text(px1 + 54, cy, text="Скачиваю", fill=fade(COL["text"]), font=(FONT, 9, "bold"))
            else:
                sx = w - 90 + dx
                col = {"ok": GREEN, "none": GREY}.get(st, GREY)
                if st == "wait":
                    self.create_oval(sx - 8, cy - 8, sx + 8, cy + 8, outline=fade(COL["line"]), width=2)
                    self.create_arc(sx - 8, cy - 8, sx + 8, cy + 8, start=(-time.monotonic() * 320) % 360, extent=110,
                                    style="arc", outline=fade(COL["accent_l"]), width=2)
                else:
                    self.create_oval(sx - 9, cy - 9, sx + 9, cy + 9, fill=fade(col), outline="")
                    g = fade("#ffffff")
                    if st == "ok":
                        self.create_line(sx - 4, cy, sx - 1, cy + 3.5, sx + 4.5, cy - 3.5, fill=g, width=2)
                    else:
                        self.create_line(sx - 4, cy, sx + 4, cy, fill=g, width=2)
            gx = w - 24 + dx
            self.create_oval(gx - 12, cy - 12, gx + 12, cy + 12, fill=fade(mix(bg, COL["accent"], xv)), outline="")
            draw_icon(self, "trash", gx, cy, 6, fade(mix(mix(bg, COL["muted"], hv), "#ffffff", xv)))
        mx = self.maxscroll()
        if mx > 0:
            area = h - self.TOP
            th = max(30, area * area / (mx + area))
            ty = self.TOP + (area - th) * (self.scroll / mx)
            rrect(self, w - 7, ty + 2, w - 3, ty + th - 2, 2, fill=COL["line"], outline="")
        # шапка поверх прокручиваемых строк
        self.create_rectangle(0, 0, w, self.HEAD, fill=COL["field"], outline="")
        total, k = len(self.items), len(self.sel)
        t1 = self.create_text(16, self.HEAD / 2, anchor="w", text=f"Установлено: {total}", fill=COL["text"],
                              font=(FONT, 10, "bold"))
        nx = self.bbox(t1)[2] + 14
        if k:
            t2 = self.create_text(nx, self.HEAD / 2, anchor="w", text=f"Выбрано: {k}",
                                  fill=COL["accent_l"], font=(FONT, 9, "bold"))
            nx = self.bbox(t2)[2] + 14
        nupd = 0 if pk else sum(1 for v in self.app.upd_state.values() if v == "update")
        if nupd:
            self.create_text(nx, self.HEAD / 2, anchor="w", text=f"Можно обновить: {nupd}", fill=BLUE,
                             font=(FONT, 9, "bold"))
        lbl = "Снять выбор" if k == total else "Выбрать все"
        self.create_text(w - 16, self.HEAD / 2, anchor="e", text=lbl, fill=mix(COL["muted"], COL["accent_l"], self.lv),
                         font=(FONT, 9, "bold"))
        self.create_line(10, self.HEAD - 1, w - 10, self.HEAD - 1, fill=COL["line"])


# ───────────────────────── каталог модов Modrinth ─────────────────────────
MR_SORTS = [("Популярные", "downloads"), ("По релевантности", "relevance"), ("Новые", "newest"),
            ("Недавно обновлённые", "updated")]
MR_TYPE = {"release": ("Релиз", GREEN), "beta": ("Бета", "#e0a43a"), "alpha": ("Альфа", RED)}
LETTER_COLORS = ["#a4161a", "#c26a1a", "#2f7d5b", "#2f6fb0", "#7a4fb0", "#b0457f"]
CATALOG_SLUGS = {s for s, _, _ in CATALOG}


class Modrinth:
    """Каталог Modrinth внутри лаунчера: поиск модов, зелёные галочки «можно установить» для выбранных
    загрузчика и версии игры, выбор нужной версии самого мода. Данные живут здесь, а canvas подключается
    на время, пока открыта страница."""
    W, H, RH, DH = 644, 268, 56, 60

    def __init__(self, app):
        self.app = app
        self.query, self.sort, self.only = "", 0, False
        self.kind = "mod"  # mod или resourcepack
        self.hits, self.total, self.err = [], 0, ""
        self.loading = False
        self.gen = 0
        self.key = None
        self.stat, self.born, self.busy = {}, {}, set()
        self.inst, self.scan_t = {}, 0.0
        self.msg = ""
        self.mode, self.det = "browse", None
        self.c, self.tick_id = None, 0
        self.scroll = self.target = self.bscroll = 0.0
        self.hov = {}
        self.mouse, self.drag = None, False
        self.t0 = time.monotonic()
        self.deb = None

    # ── связь со страницей ──
    def attach(self, c):
        self.c = c
        self.tick_id += 1
        self.mouse, self.drag = None, False
        self.born, self.hov = {}, {}
        self.t0 = time.monotonic()
        self.scroll = self.target = self.bscroll if self.mode == "browse" else 0.0
        c.bind("<Motion>", lambda e: setattr(self, "mouse", (e.x, e.y)))
        c.bind("<Leave>", lambda e: setattr(self, "mouse", None))
        c.bind("<MouseWheel>", self.wheel)
        c.bind("<Button-4>", self.wheel)
        c.bind("<Button-5>", self.wheel)
        c.bind("<ButtonPress-1>", self.press)
        c.bind("<B1-Motion>", self.dragmove)
        c.bind("<ButtonRelease-1>", self.click)
        self.scan()
        self.sync()
        self.loop(self.tick_id)

    def detach(self):
        if self.c is not None and self.mode == "browse":
            self.bscroll = self.target
        self.c = None
        self.tick_id += 1

    def loaders(self):
        if self.kind == "resourcepack":
            return ["minecraft"]  # у ресурспаков на Modrinth один «загрузчик»
        return MR_LOADERS.get(self.app.loader)

    def target_dir(self):
        return GAME_DIR / "resourcepacks" if self.kind == "resourcepack" else MODS_DIR

    def lname(self):
        return "" if self.kind == "resourcepack" else f" ({LOADER_NAMES[self.app.loader]})"

    def nover(self, title):
        if self.kind == "resourcepack":
            return f"{title}: нет версии под {self.mc()}"
        return f"{title}: под {self.mc()}{self.lname()} этого мода нет"

    def set_kind(self, i):
        self.kind = ("mod", "resourcepack")[i]
        self.mode, self.det, self.key = "browse", None, None
        self.hits, self.total, self.err = [], 0, ""
        self.loading = True

    def mc(self):
        return self.app.version.get().strip()

    def lkey(self):
        return "/".join(self.loaders() or [])

    def mkey(self, pid):
        return f"rp:{pid}" if self.kind == "resourcepack" else f"{self.app.mods_group()}:{pid}"

    def say(self, text):
        self.msg = text
        self.app.ui(self.app.mr_say)

    # ── поиск ──
    def sync(self):
        """При открытии страницы или смене загрузчика/версии подтягивает результаты."""
        if not self.loaders():
            return
        key = (self.kind, self.app.loader, self.query, self.sort, self.only, self.mc() if self.only else "")
        if key != self.key:
            self.search()
        else:
            self.check_support(self.hits)

    def type_search(self, text):
        if text.strip() == self.query:
            return
        if self.deb is not None:
            try:
                self.app.after_cancel(self.deb)
            except Exception:
                pass
        self.deb = self.app.after(450, lambda: self.do_search(text))

    def do_search(self, text):
        self.query = text.strip()
        self.back(silent=True)
        self.search()

    def on_sort(self, label):
        self.sort = next((i for i, (n, _) in enumerate(MR_SORTS) if n == label), 0)
        self.back(silent=True)
        self.search()

    def set_only(self, v):
        self.only = bool(v)
        self.back(silent=True)
        self.search()

    def on_version(self):
        if self.mode == "detail" and self.det:
            self.load_versions()
        self.sync()

    def search(self, more=False):
        loaders = self.loaders()
        if not loaders:
            return
        mc = self.mc()
        if not more:
            self.gen += 1
            self.hits, self.total = [], 0
            self.scroll = self.target = 0.0
            self.born, self.hov = {}, {}
            self.t0 = time.monotonic()
            self.key = (self.kind, self.app.loader, self.query, self.sort, self.only, mc if self.only else "")
        gen = self.gen
        offset = len(self.hits)
        self.loading, self.err = True, ""
        facets = [["project_type:" + self.kind]]
        if self.kind == "mod":
            facets.append(["categories:" + ld for ld in loaders])
        if self.only and mc:
            facets.append(["versions:" + mc])
        params = {"query": self.query, "limit": 20, "offset": offset, "index": MR_SORTS[self.sort][1],
                  "facets": json.dumps(facets)}

        def run():
            hits, total, err = [], 0, ""
            try:
                r = requests.get(f"{MR_API}/search", headers=MR_HEADERS, params=params, timeout=20)
                r.raise_for_status()
                data = r.json()
                hits, total = data.get("hits", []), data.get("total_hits", 0)
            except Exception:
                write_log("modrinth search\n" + traceback.format_exc())
                err = "Нет связи с Modrinth. Нажми, чтобы повторить."

            def done():
                if gen != self.gen:
                    return
                self.loading = False
                if err:
                    self.err = err
                    return
                now = time.monotonic()
                for hh in hits:
                    self.born[hh["project_id"]] = now
                self.hits += hits
                self.total = total
                self.check_support(hits)
            self.app.ui(done)
        threading.Thread(target=run, daemon=True).start()

    def check_support(self, hits, force=False):
        """Спрашивает у Modrinth, есть ли у каждого мода версия под выбранные игру и загрузчик."""
        loaders, mc = self.loaders(), self.mc()
        if not loaders or not mc:
            return
        lk = self.lkey()
        todo = []
        for h in hits:
            k = (h["project_id"], mc, lk)
            if force or k not in self.stat:
                self.stat[k] = "loading"
                todo.append(h["project_id"])
        if not todo:
            return

        def one(pid):
            try:
                v = mr_pick(mr_versions(pid, mc, loaders))
                res = ("ok", v) if v else ("unsupported", None)
            except Exception:
                write_log(f"modrinth support {pid} {mc}\n" + traceback.format_exc())
                res = ("error", None)
            self.stat[(pid, mc, lk)] = res

        def run():
            with ThreadPoolExecutor(6) as ex:
                list(ex.map(one, todo))
        threading.Thread(target=run, daemon=True).start()

    def status(self, pid):
        v = self.stat.get((pid, self.mc(), self.lkey()))
        if v is None or v == "loading":
            return ("loading", None)
        return v

    # ── установленные моды ──
    def inst_info(self, pid, slug):
        app = self.app
        dest = self.target_dir()
        info = app.cfg["mr_mods"].get(self.mkey(pid))
        if not info and slug and self.kind == "mod":
            info = app.cfg["opt_mods"].get(app.opt_key(slug))
        if info and info.get("file") and ((dest / info["file"]).exists()
                                          or (dest / (info["file"] + ".disabled")).exists()):
            return info
        return None

    def scan(self):
        self.scan_t = time.monotonic()
        pairs = [(h["project_id"], h.get("slug", "")) for h in self.hits]
        if self.det:
            pairs.append((self.det["pid"], self.det["slug"]))
        out = {}
        for pid, slug in pairs:
            info = self.inst_info(pid, slug)
            if info:
                out[pid] = info
        self.inst = out

    def install(self, pid, slug, title, ver, mc):
        if pid in self.busy:
            return
        self.busy.add(pid)
        threading.Thread(target=self._install, args=(pid, slug, title, ver, mc), daemon=True).start()

    def _install(self, pid, slug, title, ver, mc):
        app = self.app
        kind, dest, key = self.kind, self.target_dir(), self.mkey(pid)
        try:
            loaders = self.loaders()
            if not loaders:
                raise RuntimeError("выбери загрузчик модов")
            self.say(f"{title}: скачиваю…")
            old = self.inst_info(pid, slug)
            was_off = bool(old and not (dest / old["file"]).exists()
                           and (dest / (old["file"] + ".disabled")).exists())
            fname = mr_download(ver, dest)
            if kind == "mod":
                mr_install_deps(ver, mc, {pid}, app.cfg, loaders)
            if old and old["file"] != fname:
                for f in (dest / old["file"], dest / (old["file"] + ".disabled")):
                    f.unlink(missing_ok=True)
            if was_off and (dest / fname).exists():
                (dest / fname).rename(dest / (fname + ".disabled"))
            info = {"file": fname, "id": ver["id"], "ver": ver["version_number"], "mc": mc, "title": title}
            app.cfg["mr_mods"][key] = info
            if kind == "mod" and slug in CATALOG_SLUGS:  # тот же мод виден и на странице «Оптимизация»
                app.cfg["opt_mods"][app.opt_key(slug)] = {k: info[k] for k in ("file", "id", "ver", "mc")}
            save_cfg(app.cfg)
            self.say(f"{title}: готово ({short(ver['version_number'], 24)})")
        except Exception as e:
            write_log(f"modrinth install {pid}\n" + traceback.format_exc())
            self.say(f"{title}: ошибка — {e}")
        finally:
            self.busy.discard(pid)
            self.app.ui(self.scan)

    def remove(self, pid, slug, title):
        info = self.inst_info(pid, slug)
        if not info:
            return
        if not messagebox.askyesno("Удалить мод", f"Удалить {title}?"):
            return
        dest = self.target_dir()
        try:
            for f in (dest / info["file"], dest / (info["file"] + ".disabled")):
                f.unlink(missing_ok=True)
        except OSError as e:
            self.say(f"{title}: не получилось удалить ({e}). Закрой игру и повтори.")
            return
        cfg = self.app.cfg
        cfg["mr_mods"].pop(self.mkey(pid), None)
        if self.kind == "mod":
            cfg["opt_mods"].pop(self.app.opt_key(slug), None)
        save_cfg(cfg)
        self.say(f"{title}: удалён")
        self.scan()

    # ── подробности мода: выбор версии ──
    def open_detail(self, h):
        self.bscroll = self.target
        self.mode = "detail"
        self.det = {"pid": h["project_id"], "slug": h.get("slug", ""), "title": h.get("title", "?"),
                    "desc": h.get("description", ""), "allv": False, "t": 0.0, "vers": None, "gen": 0}
        self.scroll = self.target = 0.0
        self.hov = {}
        self.t0 = time.monotonic()
        self.scan()
        self.load_versions()

    def back(self, silent=False):
        if self.mode != "detail":
            return
        self.mode, self.det = "browse", None
        self.scroll = self.target = self.bscroll
        self.hov = {}
        self.t0 = time.monotonic()
        self.born = {}

    def load_versions(self):
        det = self.det
        det["vers"] = None
        det["gen"] += 1
        gen, pid = det["gen"], det["pid"]
        loaders = self.loaders()
        mc = None if det["allv"] else self.mc()
        if not loaders:
            det["vers"] = []
            return

        def run():
            try:
                vs = mr_project_versions(pid, loaders, mc)
            except Exception:
                write_log(f"modrinth versions {pid}\n" + traceback.format_exc())
                vs = "error"

            def done():
                if self.det is det and det["gen"] == gen:
                    det["vers"] = vs
                    self.t0 = time.monotonic()
                    self.scroll = self.target = 0.0
            self.app.ui(done)
        threading.Thread(target=run, daemon=True).start()

    def toggle_all(self):
        self.det["allv"] = not self.det["allv"]
        self.load_versions()

    # ── прокрутка и мышь ──
    def count(self):
        if self.mode == "detail":
            v = self.det["vers"] if self.det else None
            return len(v) if isinstance(v, list) else 0
        return len(self.hits)

    def top(self):
        return (self.DH if self.mode == "detail" else 0) + 6

    def maxscroll(self):
        extra = self.RH if (self.mode == "browse" and (len(self.hits) < self.total or self.loading)) else 0
        return max(0.0, self.top() + self.count() * self.RH + extra + 8 - self.H)

    def wheel(self, e):
        if getattr(e, "num", 0) == 4:
            step = -1
        elif getattr(e, "num", 0) == 5:
            step = 1
        else:
            step = -e.delta / 120 if abs(e.delta) >= 120 else (-0.4 if e.delta > 0 else 0.4)
        self.target = max(0.0, min(self.maxscroll(), self.target + step * self.RH * 1.4))

    def press(self, e):
        self.drag = e.x >= self.W - 16 and self.maxscroll() > 0
        if self.drag:
            self.dragmove(e)

    def dragmove(self, e):
        if self.drag:
            self.target = self.scroll = max(0.0, min(self.maxscroll(), e.y / self.H * self.maxscroll()))

    def hit(self, m):
        """(зона, номер строки) под мышью: back/all/site в шапке; pill, dot, row в строках."""
        if not m:
            return None
        x, y = m
        W = self.W
        if self.mode == "detail" and y < self.DH:
            if x <= 100 and 12 <= y <= 46:
                return ("back", -1)
            if W - 306 <= x <= W - 124 and y <= 36:
                return ("all", -1)
            if x >= W - 112 and y <= 36:
                return ("site", -1)
            return None
        i = int((y + self.scroll - self.top()) // self.RH)
        if not 0 <= i < self.count():
            return None
        if W - 146 <= x <= W - 22:
            return ("pill", i)
        if abs(x - (W - 176)) <= 14:
            return ("dot", i)
        return ("row", i)

    def click(self, e):
        if self.drag:
            self.drag = False
            return
        h = self.hit((e.x, e.y))
        if self.mode == "browse" and not self.hits and self.err:
            self.search()
            return
        if self.mode == "browse" and self.hits and self.err and e.y > self.top() + len(self.hits) * self.RH - self.scroll:
            self.search(more=True)
            return
        if not h:
            return
        zone, i = h
        if self.mode == "detail":
            if zone == "back":
                self.back()
            elif zone == "all":
                self.toggle_all()
            elif zone == "site":
                webbrowser.open(f"https://modrinth.com/mod/{self.det['slug'] or self.det['pid']}")
            elif zone == "pill" and isinstance(self.det["vers"], list):
                self.ver_action(self.det["vers"][i])
            return
        hh = self.hits[i]
        pid, slug = hh["project_id"], hh.get("slug", "")
        st, ver = self.status(pid)
        info = self.inst.get(pid)
        if zone == "dot":
            if st == "error":
                self.check_support([hh], force=True)
            return
        if zone == "pill":
            if pid in self.busy:
                return
            if st == "ok" and (not info or info.get("id") != ver["id"]):
                self.install(pid, slug, hh.get("title", "?"), ver, self.mc())
            elif info:
                self.open_detail(hh)
            elif st == "unsupported":
                self.say(self.nover(hh.get("title", "?")))
            elif st == "error":
                self.check_support([hh], force=True)
            else:
                self.say("Подожди, ещё проверяю версии…")
            return
        self.open_detail(hh)

    def ver_action(self, v):
        det, mc = self.det, self.mc()
        pid, slug, title = det["pid"], det["slug"], det["title"]
        if pid in self.busy:
            return
        info = self.inst.get(pid)
        if info and info.get("id") == v["id"]:
            self.remove(pid, slug, title)
        elif mc in v.get("game_versions", []):
            self.install(pid, slug, title, v, mc)
        else:
            self.say(f"Эта версия мода не для {mc}")

    # ── анимация и рисование ──
    def loop(self, tid):
        c = self.c
        if tid != self.tick_id or c is None:
            return
        try:
            if not c.winfo_exists():
                return
            self.tick()
        except Exception:
            write_log("modrinth tick\n" + traceback.format_exc())
            return
        c.after(20, lambda: self.loop(tid))

    def tick(self):
        now = time.monotonic()
        if now - self.scan_t > 1.5:
            self.scan()
        self.target = max(0.0, min(self.maxscroll(), self.target))
        d = self.target - self.scroll
        self.scroll = self.target if abs(d) < .4 else self.scroll + d * .22
        if (self.mode == "browse" and self.hits and len(self.hits) < self.total and not self.loading
                and not self.err and self.scroll > self.maxscroll() - 2 * self.RH):
            self.search(more=True)
        h = self.hit(self.mouse)
        cur = ""
        if h:
            zone, i = h
            if zone in ("back", "all", "site", "pill") or (zone == "dot" and self.dot_clickable(i)):
                cur = "hand2"
            elif zone == "row" and self.mode == "browse":
                cur = "hand2"
        self.c.configure(cursor=cur)
        self.draw(now, h)

    def dot_clickable(self, i):
        if self.mode != "browse" or i >= len(self.hits):
            return False
        return self.status(self.hits[i]["project_id"])[0] == "error"

    def hv(self, key, goal, k=.3):
        v = approach(self.hov.get(key, 0.0), goal, k)
        self.hov[key] = v
        return v

    def draw(self, now, hit):
        c = self.c
        c.delete("all")
        if not self.loaders():
            self.note(c, "Для Vanilla и OptiFine моды не нужны.\nВыбери загрузчик справа вверху: "
                         "Fabric, Quilt, Forge или NeoForge.", self.DH if self.mode == "detail" else 0)
            return
        if self.mode == "detail":
            self.draw_detail(c, now, hit)
        else:
            self.draw_browse(c, now, hit)
        mx = self.maxscroll()
        if mx > 0:
            top = self.DH if self.mode == "detail" else 0
            area = self.H - top
            th = max(34, area * area / (mx + area))
            ty = top + (area - th) * (self.scroll / mx)
            rrect(c, self.W - 9, ty + 2, self.W - 4, ty + th - 2, 2,
                  fill=COL["accent"] if self.drag else COL["line"], outline="")

    def note(self, c, text, top=0, spin=False, now=0.0):
        cx, cy = self.W / 2, top + (self.H - top) / 2
        if spin:
            r = 13
            c.create_oval(cx - r, cy - 26 - r, cx + r, cy - 26 + r, outline=COL["line"], width=3)
            c.create_arc(cx - r, cy - 26 - r, cx + r, cy - 26 + r, start=(-now * 320) % 360, extent=110,
                         style="arc", outline=COL["accent_l"], width=3)
        c.create_text(cx, cy + (6 if spin else 0), text=text, fill=COL["muted"], font=(FONT, 10), justify="center")

    def spinner(self, c, cx, cy, r, now, a=1.0):
        c.create_oval(cx - r, cy - r, cx + r, cy + r, outline=mix(COL["field"], COL["line"], a), width=3)
        c.create_arc(cx - r, cy - r, cx + r, cy + r, start=(-now * 320) % 360, extent=110, style="arc",
                     outline=mix(COL["field"], COL["accent_l"], a), width=3)

    def pill(self, c, x1, y1, x2, y2, text, kind, hv, rowbg, a, now):
        def fade(col):
            return mix(COL["field"], col, a)
        if kind == "install":
            fill = out = mix(COL["accent"], COL["accent_h"], hv)
            fg = "#ffffff"
        elif kind == "update":
            fill = out = mix(BLUE, "#ffffff", hv * .15)
            fg = "#ffffff"
        elif kind == "done":
            fill, out, fg = mix(rowbg, GREEN, .14 + .1 * hv), mix(rowbg, GREEN, .55), GREEN
        elif kind == "remove":
            fill = mix(COL["card"], RED, hv * .25)
            out = mix(COL["line"], RED, .3 + hv * .6)
            fg = mix(COL["text"], RED, hv)
        elif kind == "busy":
            fill = out = mix(rowbg, COL["accent"], .25)
            fg = COL["text"]
        else:
            fill = out = mix(rowbg, COL["off"], .6)
            fg = COL["muted"]
        rrect(c, x1, y1, x2, y2, 8, fill=fade(fill), outline=fade(out))
        tx = (x1 + x2) / 2
        if kind == "busy":
            self.spinner(c, x1 + 17, (y1 + y2) / 2, 6, now, a)
            tx += 9
        elif kind == "done":
            draw_check(c, x1 + 16, (y1 + y2) / 2, 5.5)
            tx += 8
        c.create_text(tx, (y1 + y2) / 2, text=text, fill=fade(fg), font=(FONT, 9, "bold"))

    def dot(self, c, cx, cy, kind, ch, a, now, rowbg):
        """Кружок состояния: зелёная галочка, красный крест, синяя стрелка, спиннер."""
        def fade(col):
            return mix(COL["field"], col, a)
        r = 12 + 2 * ch
        if kind == "loading":
            self.spinner(c, cx, cy, r, now, a)
            return
        col = {"ok": GREEN, "unsupported": RED, "update": BLUE}.get(kind, GREY)
        if kind == "update":
            p = 0.5 + 0.5 * math.sin(now * 4)
            rr = r + 3 + 3 * p
            c.create_oval(cx - rr, cy - rr, cx + rr, cy + rr, width=2, outline=mix(rowbg, col, 0.25 + 0.6 * (1 - p)))
        c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=fade(col), outline=fade(mix(col, "#ffffff", .25)))
        g = fade("#ffffff")
        if kind == "ok":
            c.create_line(cx - 5, cy, cx - 1.5, cy + 4, cx + 5, cy - 4, fill=g, width=2)
        elif kind == "unsupported":
            c.create_line(cx - 4, cy - 4, cx + 4, cy + 4, fill=g, width=2)
            c.create_line(cx - 4, cy + 4, cx + 4, cy - 4, fill=g, width=2)
        elif kind == "update":
            c.create_line(cx, cy + 5, cx, cy - 5, fill=g, width=2)
            c.create_line(cx - 4, cy - 1, cx, cy - 5, cx + 4, cy - 1, fill=g, width=2)
        else:
            c.create_text(cx, cy, text="!", fill=g, font=(FONT, 11, "bold"))

    def tip(self, c, cx, cy, label, ch, rowbg, col):
        w, x2 = len(label) * 6.4 + 18, cx - 22
        rrect(c, x2 - w, cy - 12, x2, cy + 12, 7, fill=mix(rowbg, COL["panel"], ch), outline=mix(rowbg, col, ch))
        c.create_text(x2 - w / 2, cy, text=label, fill=mix(rowbg, COL["text"], ch), font=(FONT, 8, "bold"))

    # браузер
    def draw_browse(self, c, now, hit):
        W, RH = self.W, self.RH
        if not self.hits:
            if self.loading:
                self.note(c, "Ищу моды…", spin=True, now=now)
            elif self.err:
                self.note(c, self.err)
            else:
                self.note(c, "Ничего не найдено.\nПопробуй другой запрос или выключи «Только совместимые».")
            return
        mc = self.mc()
        for i, h in enumerate(self.hits):
            y = 6 + i * RH - self.scroll
            if y > self.H or y + RH < 0:
                continue
            pid = h["project_id"]
            a = ease((now - self.born.get(pid, self.t0) - min(i % 20, 9) * .05) / .4)
            dx = (1 - a) * 40
            hov_row = hit is not None and hit[1] == i
            zone = hit[0] if hov_row else ""
            hv = self.hv(("r", pid), 1.0 if hov_row else 0.0, .25)
            pv = self.hv(("p", pid), 1.0 if zone == "pill" else 0.0)
            dv = self.hv(("d", pid), 1.0 if zone == "dot" else 0.0)

            def fade(col, a=a):
                return mix(COL["field"], col, a)
            hh = RH - 6
            rowbg = fade(mix(COL["card"], COL["hover"], hv))
            rrect(c, 6 + dx, y, W - 16 + dx, y + hh, 8, fill=rowbg, outline=fade(mix(COL["line"], COL["accent_d"], hv)))
            # плитка с буквой
            lc = LETTER_COLORS[sum(map(ord, pid)) % len(LETTER_COLORS)]
            rrect(c, 16 + dx, y + 7, 52 + dx, y + 43, 8, fill=fade(lc), outline="")
            c.create_text(34 + dx, y + 25, text=(h.get("title") or "?")[:1].upper(), fill=fade("#ffffff"),
                          font=(FONT, 14, "bold"))
            c.create_text(62 + dx, y + 16, anchor="w", text=short(h.get("title", "?"), 36), font=(FONT, 11, "bold"),
                          fill=fade(COL["text"]))
            c.create_text(62 + dx, y + 36, anchor="w", text=short(h.get("description", ""), 64), font=(FONT, 8),
                          fill=fade(COL["muted"]))
            c.create_text(W - 198 + dx, y + 18, anchor="e", text=fmt_num(h.get("downloads", 0)), font=(FONT, 10, "bold"),
                          fill=fade(COL["muted"]))
            c.create_text(W - 198 + dx, y + 34, anchor="e", text="скачиваний", font=(FONT, 7), fill=fade(COL["muted"]))
            # состояние и кнопка
            st, ver = self.status(pid)
            info = self.inst.get(pid)
            busy = pid in self.busy
            kind = st
            if st == "ok" and info and ver and info.get("id") != ver["id"]:
                kind = "update"
            cy = y + hh / 2
            self.dot(c, W - 176 + dx, cy, kind, dv, a, now, rowbg)
            if busy:
                pk, pt = "busy", "Скачиваю"
            elif kind == "update":
                pk, pt = "update", "Обновить"
            elif info:
                pk, pt = "done", "Установлен"
            elif st == "ok":
                pk, pt = "install", "Установить"
            elif st == "unsupported":
                pk, pt = "off", "Нет для " + short(mc, 8)
            elif st == "error":
                pk, pt = "off", "Повторить"
            else:
                pk, pt = "off", "Проверяю…"
            self.pill(c, W - 146 + dx, y + 11, W - 22 + dx, y + 39, pt, pk, pv, rowbg, a, now)
            if dv > .04:
                label = {"ok": f"Можно установить на {mc}",
                         "unsupported": f"Нет для {mc}{self.lname()}",
                         "update": "Есть новая версия", "loading": "Проверяю…",
                         "error": "Нет связи — нажми, чтобы повторить"}.get(kind, "")
                col = {"ok": GREEN, "unsupported": RED, "update": BLUE}.get(kind, GREY)
                self.tip(c, W - 176 + dx, cy, label, dv, rowbg, col)
        if len(self.hits) < self.total or self.loading:
            y = 6 + len(self.hits) * RH - self.scroll
            if self.err:
                c.create_text(W / 2, y + 22, text=self.err, fill=COL["muted"], font=(FONT, 9))
            elif y < self.H:
                self.spinner(c, W / 2, y + 22, 9, now)

    # подробности мода
    def draw_detail(self, c, now, hit):
        W, RH, DH = self.W, self.RH, self.DH
        det = self.det
        vers = det["vers"]
        if vers is None:
            self.note(c, "Загружаю версии…", DH, spin=True, now=now)
        elif vers == "error":
            self.note(c, "Нет связи с Modrinth.\nЗакрой и открой мод ещё раз.", DH)
        elif not vers:
            self.note(c, f"Для {self.mc()}{self.lname()} версий нет.\n"
                         "Включи «Все версии игры», чтобы посмотреть остальные.", DH)
        else:
            for i, v in enumerate(vers):
                y = DH + 6 + i * RH - self.scroll
                if y > self.H or y + RH < DH:
                    continue
                self.draw_ver(c, i, v, y, now, hit)
        # шапка поверх прокручиваемых строк
        c.create_rectangle(0, 0, W, DH, fill=COL["field"], outline="")
        c.create_line(10, DH - 1, W - 10, DH - 1, fill=COL["line"])
        zone = hit[0] if hit and hit[1] == -1 else ""
        bv = self.hv(("h", "back"), 1.0 if zone == "back" else 0.0)
        av = self.hv(("h", "all"), 1.0 if zone == "all" else 0.0)
        sv = self.hv(("h", "site"), 1.0 if zone == "site" else 0.0)
        rrect(c, 10, 14, 92, 44, 8, fill=mix(COL["card"], COL["hover"], bv), outline=mix(COL["line"], COL["accent"], bv * .8))
        col = mix(COL["muted"], COL["text"], bv)
        c.create_line(30 - 2 * bv, 23, 23 - 2 * bv, 29, 30 - 2 * bv, 35, fill=col, width=2)
        c.create_text(40 - 2 * bv, 29, anchor="w", text="Назад", fill=col, font=(FONT, 9, "bold"))
        c.create_text(104, 21, anchor="w", text=short(det["title"], 30), fill=COL["text"], font=(FONT, 12, "bold"))
        c.create_text(104, 44, anchor="w", text=short(det["desc"], 92), fill=COL["muted"], font=(FONT, 8))
        # переключатель «Все версии игры»
        det["t"] = approach(det["t"], 1.0 if det["allv"] else 0.0, .25)
        tx = W - 306
        rrect(c, tx, 14, tx + 34, 32, 9, fill=mix(COL["off"], COL["accent"], det["t"]), outline="")
        kx = tx + 9 + 16 * det["t"]
        c.create_oval(kx - 6, 17, kx + 6, 29, fill=mix("#bfb2b2", "#ffffff", det["t"]), outline="")
        c.create_text(tx + 44, 23, anchor="w", text="Все версии игры", font=(FONT, 9),
                      fill=mix(COL["muted"], COL["text"], max(av, det["t"])))
        rrect(c, W - 104, 12, W - 22, 34, 8, fill=mix(COL["card"], COL["hover"], sv),
              outline=mix(COL["line"], COL["accent"], sv * .8))
        c.create_text(W - 63, 23, text="На сайте", fill=mix(COL["muted"], COL["text"], sv), font=(FONT, 9, "bold"))

    def draw_ver(self, c, i, v, y, now, hit):
        W, RH = self.W, self.RH
        det, mc, loaders = self.det, self.mc(), self.loaders() or []
        vid = v["id"]
        a = ease((now - self.t0 - min(i, 9) * .05) / .4)
        dx = (1 - a) * 40
        hov_row = hit is not None and hit[1] == i
        zone = hit[0] if hov_row else ""
        hv = self.hv(("r", vid), 1.0 if hov_row else 0.0, .25)
        pv = self.hv(("p", vid), 1.0 if zone == "pill" else 0.0)

        def fade(col, a=a):
            return mix(COL["field"], col, a)
        hh = RH - 6
        rowbg = fade(mix(COL["card"], COL["hover"], hv))
        rrect(c, 6 + dx, y, W - 16 + dx, y + hh, 8, fill=rowbg, outline=fade(mix(COL["line"], COL["accent_d"], hv)))
        ok = mc in v.get("game_versions", []) and any(ld in loaders for ld in v.get("loaders", []))
        tname, tcol = MR_TYPE.get(v.get("version_type"), ("Версия", GREY))
        tw = len(tr(tname)) * 6.4 + 18
        rrect(c, 18 + dx, y + 8, 18 + tw + dx, y + 26, 8, fill=fade(mix(COL["card"], tcol, .22)),
              outline=fade(mix(COL["card"], tcol, .6)))
        c.create_text(18 + tw / 2 + dx, y + 17, text=tname, font=(FONT, 8, "bold"), fill=fade(tcol))
        c.create_text(18 + tw + 10 + dx, y + 17, anchor="w", text=short(v.get("version_number", "?"), 24),
                      font=(FONT, 11, "bold"), fill=fade(COL["text"]))
        sub = " · ".join(x for x in (mc_range(v.get("game_versions") or []), fmt_date(v.get("date_published"))) if x)
        c.create_text(20 + dx, y + 38, anchor="w", text=short(sub, 60), font=(FONT, 8), fill=fade(COL["muted"]))
        c.create_text(W - 198 + dx, y + 18, anchor="e", text=fmt_num(v.get("downloads", 0)), font=(FONT, 10, "bold"),
                      fill=fade(COL["muted"]))
        c.create_text(W - 198 + dx, y + 34, anchor="e", text="скачиваний", font=(FONT, 7), fill=fade(COL["muted"]))
        info = self.inst.get(det["pid"])
        same = bool(info and info.get("id") == vid)
        cy = y + hh / 2
        self.dot(c, W - 176 + dx, cy, "ok" if ok else "unsupported", 0.0, a, now, rowbg)
        if det["pid"] in self.busy:
            pk, pt = "busy", "Скачиваю"
        elif same:
            pk, pt = "remove", "Удалить"
        elif not ok:
            pk, pt = "off", "Не для " + short(mc, 8)
        else:
            pk, pt = "install", "Заменить" if info else "Установить"
        self.pill(c, W - 146 + dx, y + 11, W - 22 + dx, y + 39, pt, pk, pv, rowbg, a, now)


# ───────────────────────── приложение ─────────────────────────
class GuideDialog(tk.Toplevel):
    """Красивая инструкция: карточки со значком, заголовком и текстом, переключаются кнопками и стрелками."""
    W, H = 600, 420

    def __init__(self, app):
        super().__init__(app)
        self.app, self.i, self.gen = app, 0, 0
        self.withdraw()
        self.title(tr("Инструкция"))
        self.configure(bg=COL["bg"])
        self.resizable(False, False)
        try:
            self.transient(app)
            ico = getattr(app, "_icon", None)
            if ico is not None:
                self.iconphoto(False, ico)
        except Exception:
            pass
        self.cv = tk.Canvas(self, width=self.W, height=self.H, bg=COL["bg"], highlightthickness=0)
        self.cv.pack()
        self.bind("<Escape>", lambda e: self.close())
        self.bind("<Right>", lambda e: self.step(1))
        self.bind("<Return>", lambda e: self.step(1))
        self.bind("<Left>", lambda e: self.step(-1))
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.update_idletasks()
        try:
            x = app.winfo_rootx() + (app.winfo_width() - self.W) // 2
            y = app.winfo_rooty() + (app.winfo_height() - self.H) // 2
        except Exception:
            x, y = 200, 120
        self.geometry(f"+{max(0, x)}+{max(0, y)}")
        self.draw(0)
        dark_titlebar(self)
        self.deiconify()
        dark_titlebar(self)  # на части систем цвет полосы применяется только к уже показанному окну
        self.focus_force()

    def step(self, d):
        n = len(GUIDE_STEPS)
        j = self.i + d
        if j >= n:
            self.close()
        elif j >= 0:
            self.i = j
            self.draw(d)

    def close(self):
        self.app.cfg["guide_seen"] = True
        save_cfg(self.app.cfg)
        self.app._guide = None
        self.destroy()

    def draw(self, direction):
        cv, W, H, n = self.cv, self.W, self.H, len(GUIDE_STEPS)
        cv.delete("all")
        icon, title, body = GUIDE_STEPS[self.i]
        cx = W / 2
        rrect(cv, 14, 14, W - 14, H - 14, 16, fill=COL["card"], outline=COL["line"])
        cv.create_text(36, 34, anchor="w", text=f"{self.i + 1} / {n}", fill=COL["muted"], font=(FONT, 9, "bold"))
        cv.create_oval(cx - 48, 54, cx + 48, 150, fill=COL["sel"], outline=COL["accent"], width=2, tags="slide")
        draw_icon(cv, icon, cx, 102, 24, COL["accent_l"], tag="slide")
        cv.create_text(cx, 186, text=title[0], fill=COL["text"], font=(FONT, 17, "bold"), width=W - 80,
                       justify="center", tags="slide")
        cv.create_text(cx, 222, anchor="n", text=body[0], fill=COL["muted"], font=(FONT, 10), width=W - 100,
                       justify="center", tags="slide")
        for k in range(n):  # точки-страницы: текущая вытянута
            on = k == self.i
            x0 = cx + (k - (n - 1) / 2) * 18
            if on:
                rrect(cv, x0 - 8, 331, x0 + 8, 337, 3, fill=COL["accent"], outline="")
            else:
                cv.create_oval(x0 - 3, 331, x0 + 3, 337, fill=COL["off"], outline="")
        last = self.i == n - 1
        CButton(cv, W - 150, 358, 118, 36, "Начать" if last else "Далее", lambda: self.step(1), size=10)
        if self.i > 0:
            CButton(cv, W - 272, 358, 110, 36, "Назад", lambda: self.step(-1), primary=False, size=10)
        if not last:
            t = cv.create_text(36, 376, anchor="w", text="Пропустить", fill=COL["muted"], font=(FONT, 9, "bold"),
                               tags="skip")
            cv.tag_bind("skip", "<Enter>", lambda e: cv.itemconfig(t, fill=COL["text"]))
            cv.tag_bind("skip", "<Leave>", lambda e: cv.itemconfig(t, fill=COL["muted"]))
            cv.tag_bind("skip", "<ButtonRelease-1>", lambda e: self.close())
        if direction:  # содержимое мягко выезжает с той стороны, куда листаем
            self.gen += 1
            g, st, dx, frames = self.gen, {"f": 0, "at": 46.0 * direction}, 46.0 * direction, 10
            cv.move("slide", dx, 0)

            def loop():
                if g != self.gen:
                    return
                st["f"] += 1
                goal = dx * (1 - ease(st["f"] / frames))
                try:
                    cv.move("slide", goal - st["at"], 0)
                except tk.TclError:
                    return
                st["at"] = goal
                if st["f"] < frames:
                    self.after(16, loop)
            self.after(16, loop)


class ChangelogDialog(tk.Toplevel):
    """Рамка «Что нового»: показывается один раз после каждого обновления лаунчера."""
    W, H, ROW = 560, 490, 62

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.items = changelog_items()
        self.H = max(self.H, 100 + max(1, len(self.items)) * self.ROW + 86)   # высота растёт вместе со списком
        self.withdraw()
        self.title(tr("Что нового"))
        self.configure(bg=COL["bg"])
        self.resizable(False, False)
        try:
            self.transient(app)
            ico = getattr(app, "_icon", None)
            if ico is not None:
                self.iconphoto(False, ico)
        except Exception:
            pass
        self.cv = tk.Canvas(self, width=self.W, height=self.H, bg=COL["bg"], highlightthickness=0)
        self.cv.pack()
        self.bind("<Escape>", lambda e: self.close())
        self.bind("<Return>", lambda e: self.close())
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.update_idletasks()
        try:
            x = app.winfo_rootx() + (app.winfo_width() - self.W) // 2
            y = app.winfo_rooty() + (app.winfo_height() - self.H) // 2
        except Exception:
            x, y = 200, 100
        self.geometry(f"+{max(0, x)}+{max(0, y)}")
        self.draw()
        dark_titlebar(self)
        self.deiconify()
        dark_titlebar(self)
        self.focus_force()

    def draw(self):
        cv, W, H = self.cv, self.W, self.H
        rrect(cv, 8, 8, W - 8, H - 8, 18, fill="", outline=COL["accent_d"], width=2)   # внешняя рамка
        rrect(cv, 14, 14, W - 14, H - 14, 14, fill=COL["card"], outline=COL["line"])
        rrect(cv, 44, 14, W - 44, 18, 2, fill=COL["accent"], outline="")                 # яркая полоска сверху
        cv.create_text(36, 52, anchor="w", text="Что нового", fill=COL["text"], font=(FONT, 20, "bold"))
        rrect(cv, W - 150, 38, W - 36, 64, 13, fill=COL["sel"], outline=COL["accent"])
        cv.create_text(W - 93, 51, text=f"v{LAUNCHER_VERSION}", fill=COL["accent_l"], font=(FONT, 10, "bold"))
        cv.create_line(36, 82, W - 36, 82, fill=COL["line"])
        if not self.items:
            cv.create_text(W / 2, 170, text="Список изменений для этой версии пока пуст.", fill=COL["muted"],
                           font=(FONT, 10), tags="rows")
        for i, (icon, title, text) in enumerate(self.items):
            y = 100 + i * self.ROW
            cv.create_oval(36, y, 72, y + 36, fill=COL["sel"], outline=COL["accent"], width=2, tags="rows")
            draw_icon(cv, icon, 54, y + 18, 9 if icon != "logo" else 8, COL["accent_l"], tag="rows")
            cv.create_text(88, y + 2, anchor="nw", text=title[0], fill=COL["text"], font=(FONT, 11, "bold"),
                           tags="rows")
            cv.create_text(88, y + 22, anchor="nw", text=text[0], fill=COL["muted"], font=(FONT, 9),
                           width=W - 140, tags="rows")
        CButton(cv, W / 2 - 70, H - 62, 140, 38, "Отлично", self.close, size=11)
        # список мягко поднимается на место
        cv.move("rows", 0, 18)
        st = {"f": 0, "at": 18.0}

        def loop():
            st["f"] += 1
            goal = 18 * (1 - ease(st["f"] / 12))
            try:
                cv.move("rows", 0, goal - st["at"])
            except tk.TclError:
                return
            st["at"] = goal
            if st["f"] < 12:
                self.after(16, loop)
        self.after(16, loop)

    def close(self):
        self.app.cfg["seen_version"] = LAUNCHER_VERSION
        save_cfg(self.app.cfg)
        self.app._guide = None
        self.destroy()
        self.app.after(250, self.app.guide_if_new)


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        sys.setswitchinterval(0.0005)  # пока идёт заставка, фоновые потоки не должны отнимать у неё кадры
        self._snd_go, self._snd_ready, self._snd_started = threading.Event(), threading.Event(), threading.Event()
        self._snd_t0 = None          # момент, когда мелодия реально пошла: по нему считается вся заставка
        self._splash_busy = False    # пока идёт основная часть заставки, тяжёлую работу откладываем
        self._plan = None
        self.upd_state, self.upd_ver = {}, {}   # файл -> ok / update / none / busy, файл -> версия на Modrinth
        self.upd_checking = self._upd_busy = self._upd_keep = False
        self._upd_sig, self._upd_t, self._hash_cache = None, 0.0, {}
        self.withdraw()  # не показываем окно, пока не покрасим заголовок: иначе он мигает белым
        self.title(f"Ember Launcher {LAUNCHER_VERSION}")
        self.geometry(f"{SIDE + BW}x{BH}")
        self.resizable(True, True)
        self.minsize(SIDE + BW, BH)
        self.new_install = not CFG_FILE.exists()  # конфига ещё нет: лаунчер запущен впервые
        self.cfg = load_cfg()
        if sys.platform == "win32" and self.cfg["welcome_sound"] != "off":
            threading.Thread(target=self._welcome_sound, daemon=True).start()
        else:
            self._snd_ready.set()
            self._snd_started.set()
        COL.update(THEMES[self.cfg["theme"]]["col"])
        set_language(self.cfg["lang"])
        self.configure(bg=COL["panel"])
        self._icon = make_window_icon()
        self.iconphoto(True, self._icon)

        # переменные
        self.nick = tk.StringVar(value=self.cfg["nick"])
        self.version = tk.StringVar(value=self.cfg["version"])
        self.loader = self.cfg["loader"]
        self.lv = {}
        self.show_all = bool(self.cfg["show_all"])
        self.vtypes = {}
        self.vlist = []
        self.ram = tk.IntVar(value=self.cfg["ram"])
        self.jvm = tk.StringVar(value=self.cfg["jvm_args"])
        self.close_on_start = tk.BooleanVar(value=self.cfg["close_on_start"])
        self.snap_var = tk.BooleanVar(value=self.show_all)
        self.ely_skins = tk.BooleanVar(value=self.cfg["ely_skins"])
        self.music_on = tk.BooleanVar(value=self.cfg["music_on"])
        self.music_vol = tk.IntVar(value=self.cfg["music_vol"])
        self.welcome_vol = tk.IntVar(value=self.cfg["welcome_vol"])
        self._games, self._save_job = 0, None   # сколько игр сейчас запущено (пока идёт игра, мелодия молчит)
        self.new_menu = tk.BooleanVar(value=self.cfg["new_menu"])
        self.new_ui = tk.BooleanVar(value=self.cfg["new_ui"])
        UI["t"] = 1.0 if self.cfg["new_ui"] else 0.0
        if self.cfg["new_ui"]:
            self.geometry(f"{SIDE + BW}x{BH + TOPH}")
            self.minsize(SIDE + BW, BH + TOPH)
        self._ui_gen = 0
        self.dim_var = tk.IntVar(value=self.cfg["bg_dim"])
        self.status = tk.StringVar(value="Готов к запуску")
        self.acc_user = tk.StringVar()
        self.acc_pass = tk.StringVar()
        self.acc_add = "ely"
        self.acc_nick = tk.StringVar()
        self.alist = None
        self.form_widgets = []
        self.skin_raw, self.skin_figs, self.skin_heads = {}, {}, {}
        self.skin3d_cache, self.sk_cur = {}, None
        self.sk_ang = self.sk_vel = 0.0
        self.sk_job = None
        self.skin_pending, self.skin_time = set(), {}
        self.acc_msg = ""
        self.versions = [self.cfg["version"]]
        self.playing = False
        self.prog_value, self.prog_max = 0, 1
        self.status_item = self.prog_fill = self.ram_item = self.mod_list = None
        self.page_widgets = []
        self.dds, self.open_dd = [], None
        self._inst_cache = (0.0, [])
        # раздел «Оптимизация»
        self.opt_ver = tk.StringVar(value=self.cfg["version"])
        self.opt_st = {s: {"status": "loading", "latest": None, "busy": False, "want": None}
                       for s, _, _ in CATALOG}
        self.opt_on, self.opt_inst, self.opt_cache = {}, {}, {}
        self.opt_tog = {s: 0.0 for s, _, _ in CATALOG}
        self.opt_hov = {s: 0.0 for s, _, _ in CATALOG}
        self.opt_chov = {s: 0.0 for s, _, _ in CATALOG}
        self.opt_col = {s: GREY for s, _, _ in CATALOG}
        self.opt_gen, self.opt_t0 = 0, 0.0
        self.opt_scroll = self.opt_target = 0.0
        self.oc = self.opt_sub = self.opt_job = self.opt_mouse = None
        self.opt_drag = False
        self.opt_msg_text = "Переключатель включает и выключает мод. Версию игры выбери справа."
        # Modrinth, настройки и оформление
        self.mr = Modrinth(self)
        self.mr_sub = None
        self.mr_q = tk.StringVar()
        self.mr_sort_var = tk.StringVar(value=MR_SORTS[0][0])
        self.mr_only_var = tk.BooleanVar(value=False)
        self.set_tab = 0
        self.mods_tab = 0  # вкладка страницы «Моды»: 0 — моды, 1 — ресурспаки
        self._snow, self._snow_job = [], None
        self._guide = None
        self.look_group = []
        self.bg_thumb = (None, None)
        self.dim_job = None
        self.bg_imgs, self.bg_failed = {}, False
        self.bg_gen = self.wipe_gen = self.slide_gen = 0
        self._wipe_img = self.wipe_key = None
        self._remap_dup = False
        self.win_size = (SIDE + BW, BH)
        self._base, self._size_job, self._fill_img, self.fill_gen = None, None, None, 0
        self._small = None
        self._splash = None
        self.tw = None
        self.current = "play"
        self.status.trace_add("write", self._on_status)

        # боковая панель
        # окно можно растягивать и разворачивать: сам интерфейс держит свой размер и стоит по центру
        self.fill = tk.Label(self, bd=0, highlightthickness=0, bg=COL["bg"])
        self.fill.place(x=0, y=0, relwidth=1, relheight=1)
        self.bind("<Configure>", self._on_resize)
        self.stage = tk.Frame(self, bg=COL["bg"])
        self.stage.place(relx=.5, rely=.5, anchor="center", width=SIDE + BW, height=BH)
        self.side = tk.Frame(self.stage, bg=COL["panel"], width=SIDE)
        self.side.pack(side="left", fill="y")
        self.side.pack_propagate(False)
        self.logo = tk.Canvas(self.side, width=SIDE, height=LOGOH, bg=COL["panel"], highlightthickness=0)
        self.logo.pack()
        self.logo_hv = self.logo_hg = 0.0
        self._logo_anim = type("LogoAnim", (), {})()
        self.draw_logo()
        self.navs = {}
        for key, icon, text in (("play", "play", "Играть"), ("mods", "mods", "Моды"), ("mr", "globe", "Modrinth"),
                                ("bedrock", "bedrock", "Bedrock"),
                                ("opt", "bolt", "Оптимизация"), ("lang", "code", "Код игры"),
                                ("settings", "gear", "Настройки"),
                                ("account", "user", "Аккаунт")):
            n = Nav(self.side, icon, text, lambda k=key: self.go_page(k))
            n.pack()
            self.navs[key] = n

        # верхняя панель нового интерфейса: пока интерфейс старый, она свёрнута
        self.top = tk.Canvas(self.stage, bg=COL["bg"], height=TOPH, highlightthickness=0)
        self.top.bind("<Configure>", lambda e: self.draw_top())
        self.tlogo = tk.Canvas(self.top, width=40, height=36, bg=COL["panel"], highlightthickness=0)
        self.tlogo.place(x=16, y=10)
        self.tinner = tk.Frame(self.top, bg=COL["panel"])
        self.tinner.place(relx=.5, rely=.5, anchor="center")
        self.tver = tk.Canvas(self.top, width=64, height=36, bg=COL["panel"], highlightthickness=0)
        self.tver.place(relx=1.0, x=-14, y=10, anchor="ne")
        self.navs2 = {}
        for key, icon, text in (("play", "play", "Играть"), ("mods", "mods", "Моды"), ("mr", "globe", "Modrinth"),
                                ("bedrock", "bedrock", "Bedrock"), ("opt", "bolt", "Оптимизация"),
                                ("lang", "code", "Код игры"), ("settings", "gear", "Настройки"),
                                ("account", "user", "Аккаунт")):
            n = NavTop(self.tinner, icon, text, lambda k=key: self.go_page(k))
            n.pack(side="left")
            self.navs2[key] = n

        self.ver_label = tk.Canvas(self.side, width=SIDE, height=30, bg=COL["panel"], highlightthickness=0)
        self.ver_label.pack(side="bottom")
        self.ver_label.create_text(SIDE // 2, 9, text="Ember Launcher", fill=COL["off"], font=(FONT, 7))
        self.ver_label.create_text(SIDE // 2, 21, text=f"v{LAUNCHER_VERSION}", fill=COL["muted"],
                                   font=(FONT, 9, "bold"))

        # рабочая область: один canvas, фон + элементы поверх
        self.cv = tk.Canvas(self.stage, width=BW, height=BH, bg=COL["bg"], highlightthickness=0)
        self.cv.pack(side="left")
        self.cv.create_image(0, 0, anchor="nw", tags="bg")
        self.bind("<ButtonPress-1>", self.on_click_any, add="+")
        self.show("play")
        self.layout_ui(UI["t"])
        self.apply_ui_t()

        # стартовый экран: лежит поверх меню и страницы, пока не выбран раздел
        self.home = tk.Canvas(self.stage, width=SIDE + BW, height=BH, bg=COL["bg"], highlightthickness=0)
        self._home_bg = self._home_small = None
        self._home_busy = False
        if self.cfg["new_menu"]:   # без галочки в настройках лаунчер открывается сразу на странице, как раньше
            self.build_home()
            self.home.place(x=0, y=0, width=self.home_size()[0], height=self.home_size()[1])
        self.logo.configure(cursor="hand2" if self.cfg["new_menu"] else "")
        self.tlogo.configure(cursor="hand2" if self.cfg["new_menu"] else "")
        for lg in (self.logo, self.tlogo):
            lg.bind("<ButtonRelease-1>", lambda e: self.cfg["new_menu"] and self.open_home())
            lg.bind("<Enter>", lambda e: self.cfg["new_menu"] and self.logo_go(1.0))
            lg.bind("<Leave>", lambda e: self.logo_go(0.0))

        threading.Thread(target=self.load_versions, daemon=True).start()
        self.rebuild_bg(quiet=True)
        self.snow_sync()
        self.style_titlebar()
        try:
            self.attributes("-alpha", 0.0)  # окно появится сразу под заставкой, без мелькания интерфейса
        except Exception:
            pass
        self.deiconify()
        self.update()
        self.start_splash()
        self.after(900, self.maybe_guide)
        self.after(700, self.music_boot)

    def maybe_guide(self):
        """После заставки: «Что нового» после обновления, а при первом запуске ещё и инструкция."""
        if self._splash is not None:
            self.after(500, self.maybe_guide)
            return
        if self.new_install:  # новому пользователю список изменений не нужен: сразу инструкция
            self.cfg["seen_version"] = LAUNCHER_VERSION
            save_cfg(self.cfg)
        if self.cfg.get("seen_version") != LAUNCHER_VERSION:
            if changelog_items():
                self._guide = ChangelogDialog(self)
                return
            self.cfg["seen_version"] = LAUNCHER_VERSION
            save_cfg(self.cfg)
        self.guide_if_new()

    def guide_if_new(self):
        if not self.cfg.get("guide_seen"):
            self.open_guide()

    def open_changelog(self):
        if self._guide is not None:
            try:
                self._guide.lift()
                self._guide.focus_force()
                return
            except tk.TclError:
                self._guide = None
        self._guide = ChangelogDialog(self)

    def open_guide(self):
        if self._guide is not None:
            try:
                self._guide.lift()
                self._guide.focus_force()
                return
            except tk.TclError:
                self._guide = None
        self._guide = GuideDialog(self)

    # ── новогодний снег: хлопья падают позади интерфейса, только у темы со snow ──
    def snow_sync(self):
        on = bool(THEMES[self.cfg["theme"]].get("snow"))
        if on and not self._snow:
            for _ in range(48):
                r = random.choice((1.2, 1.6, 2.0, 2.6))
                x, y = random.uniform(0, BW), random.uniform(0, BH)
                it = self.cv.create_oval(x - r, y - r, x + r, y + r, fill="#dcecff", outline="", tags="snow")
                self._snow.append([it, x, y, r, .35 + r * .28, random.uniform(0, 6.28)])
            self.cv.tag_raise("snow", "bg")
            if self._snow_job is None:
                self._snow_tick()
        elif not on and self._snow:
            if self._snow_job is not None:
                try:
                    self.after_cancel(self._snow_job)
                except Exception:
                    pass
                self._snow_job = None
            self.cv.delete("snow")
            self._snow = []

    def _snow_tick(self):
        self._snow_job = None
        if not self._snow:
            return
        try:
            t = time.monotonic()
            for f in self._snow:
                it, x, y, r, sp, ph = f
                y += sp
                x += math.sin(t * .9 + ph) * .35
                if y > BH + 4:
                    y, x = -4, random.uniform(0, BW)
                f[1], f[2] = x, y
                self.cv.coords(it, x - r, y - r, x + r, y + r)
        except tk.TclError:
            return
        self._snow_job = self.after(33, self._snow_tick)

    def on_click_any(self, e):
        """Клик мимо открытого списка закрывает его."""
        dd = self.open_dd
        if dd is None or e.widget is dd.pop:
            return
        if e.widget is self.cv and dd.x <= e.x <= dd.x + dd.w and dd.y <= e.y <= dd.y + dd.h:
            return
        dd.close()

    # ── фон: сборка, плавная смена ──
    def bg_key(self):
        if self.current == "settings" and self.set_tab == 1:
            return "look"
        if self.current == "settings" and self.set_tab in (2, 3):
            return "support"
        return self.current

    def rebuild_bg(self, animate=False, quiet=False):
        """Пересобирает фон под выбранные тему и картинку. Вернёт False, если свой фон не открылся."""
        th = THEMES[self.cfg["theme"]]
        kind, dim = self.cfg["bg"], self.cfg["bg_dim"]
        pix = None
        if kind == "custom":
            try:
                pix = load_custom_pixels(self.cfg["bg_custom"], self, th["bgc"])
            except Exception as e:
                write_log("custom bg\n" + traceback.format_exc())
                if not quiet:
                    messagebox.showerror("Фон", f"Не получилось открыть картинку:\n{e}")
                    return False
                kind = self.cfg["bg"] = "claws"
        self.bg_gen += 1
        gen = self.bg_gen
        first = self.bg_key()
        order = [first] + [k for k in PANELS if k != first]

        def work():
            with BG_LOCK:
                try:
                    if gen != self.bg_gen:
                        return
                    base = make_base(kind, th, dim, pix)
                    self._base = base
                    self._send_fill(base)
                    sent = False
                    for k in order:
                        if gen != self.bg_gen:
                            return
                        data = {k: rows_to_tk(compose_page(base, PANELS[k], th))}
                        self.after(0, lambda d=data: self.apply_bg(d, gen, animate))
                        sent = True
                except Exception:
                    write_log("build_bg\n" + traceback.format_exc())
                    self.after(0, self.bg_broken)
        threading.Thread(target=work, daemon=True).start()
        return True

    def _send_fill(self, base):
        self.fill_gen += 1
        fg = self.fill_gen
        try:
            self._small = make_small(base)
            s, gw, gh, z = upscale_fill(self._small, *self.win_size)
        except Exception:
            write_log("blur_fill\n" + traceback.format_exc())
            return
        self.after(0, lambda: self.apply_fill(s, gw, gh, z, fg))

    def apply_fill(self, s, gw, gh, z, fg):
        if fg != self.fill_gen:
            return
        try:
            img = tk.PhotoImage(width=gw, height=gh)
            img.put(s, to=(0, 0))
            self._fill_img = img.zoom(z)
            self.fill.configure(image=self._fill_img)
            self.home_refresh_bg()
        except Exception:
            write_log("apply_fill\n" + traceback.format_exc())

    def _on_resize(self, e):
        if e.widget is not self:
            return
        size = (max(e.width, SIDE + BW), max(e.height, BH))
        if size == self.win_size:
            return
        self.win_size = size
        if self._small is not None:  # сразу грубый, но уже закрашенный фон, чтобы не мелькал чёрный
            try:
                s, gw, gh, z = upscale_fill(self._small, size[0], size[1], 16)
                self.fill_gen += 1
                self.apply_fill(s, gw, gh, z, self.fill_gen)
            except Exception:
                write_log("coarse fill\n" + traceback.format_exc())
        if self._size_job:
            self.after_cancel(self._size_job)
        self._size_job = self.after(120, self.refill)

    def refill(self):
        self._size_job = None
        small = self._small
        if small is None:
            return
        self.fill_gen += 1
        fg, size = self.fill_gen, self.win_size

        def work():
            try:
                s, gw, gh, z = upscale_fill(small, *size)
                self.after(0, lambda: self.apply_fill(s, gw, gh, z, fg))
            except Exception:
                write_log("refill\n" + traceback.format_exc())
        threading.Thread(target=work, daemon=True).start()

    def style_titlebar(self):
        dark_titlebar(self)

    # ── приветствие при запуске: картинка идёт в такт мелодии и заканчивается вместе с ней ──
    SPLASH_WIN = 0.3     # окно проявляется чёрным за это время
    SPLASH_FADE = 0.9    # растворение в конце (совпадает с затуханием мелодии)
    SND_LATENCY = 0.08   # пока звук дойдёт от вызова PlaySound до динамиков, проходит около 80 мс
    # когда что проявляется: (начало, длительность) в секундах от первого звука; начала совпадают с нотами
    SPLASH_CUES = {
        "ember":   {"cube": (0.30, 0.8), "hello": (0.62, 0.7), "name": (0.95, 0.8), "ver": (1.32, 0.7)},
        "bell":    {"cube": (0.00, 0.9), "hello": (1.05, 0.7), "name": (1.90, 0.8), "ver": (2.50, 0.7)},
        "crystal": {"cube": (0.00, 0.6), "hello": (0.16, 0.6), "name": (0.32, 0.7), "ver": (0.64, 0.6)},
        "gong":    {"cube": (0.00, 1.2), "hello": (0.50, 0.9), "name": (0.80, 1.0), "ver": (1.40, 0.8)},
        "fire":    {"cube": (0.20, 1.2), "hello": (0.90, 0.9), "name": (1.20, 1.0), "ver": (1.80, 0.8)},
    }

    def splash_plan(self, kind):
        """Расписание заставки: общая длина равна длине мелодии, а надписи появляются на её нотах."""
        plan = dict(self.SPLASH_CUES.get(kind) or self.SPLASH_CUES["ember"])
        last = max(s + d for s, d in plan.values())
        total = WELCOME_DUR.get(kind, WELCOME_DUR["ember"])
        plan.update(total=total, hold=max(total - self.SPLASH_FADE, last + 0.2), anim_end=last)
        return plan

    def _welcome_sound(self):
        """Звук готовится заранее (из кэша на диске или считается), а играет по сигналу в момент первого кадра."""
        kind = self.cfg["welcome_sound"]
        try:
            load_welcome(kind, self.cfg["welcome_vol"])
            self._snd_ready.set()
            if not self._snd_go.wait(10):
                return
            self._snd_t0 = time.monotonic()
            self._snd_started.set()
            play_welcome(kind, volume=self.cfg["welcome_vol"])
        except Exception:
            write_log("welcome sound\n" + traceback.format_exc())
        finally:
            self._snd_ready.set()
            self._snd_started.set()

    # ── мелодия лаунчера ──
    def music_boot(self):
        """Мелодия начинается, когда закончилась заставка со звуком приветствия."""
        if self._splash is not None:
            self.after(400, self.music_boot)
            return
        self.music_apply()

    def music_apply(self):
        if sys.platform != "win32":
            return
        try:
            if self.cfg.get("music_on") and self._games <= 0:
                p = find_music()
                if p is None:
                    write_log(f"music: файл {MUSIC_FILE} не найден")
                    return
                MUSIC.play(p, self.cfg["music_vol"])
            else:
                MUSIC.stop()
        except Exception:
            write_log("music apply\n" + traceback.format_exc())

    def on_music_toggle(self):
        self.cfg["music_on"] = bool(self.music_on.get())
        save_cfg(self.cfg)
        self.music_apply()

    def save_soon(self):
        """Ползунок двигают мышью: в файл пишем не на каждый пиксель, а когда он затих."""
        if self._save_job:
            try:
                self.after_cancel(self._save_job)
            except Exception:
                pass
        self._save_job = self.after(350, lambda: save_cfg(self.cfg))

    def on_music_vol(self, v):
        self.cfg["music_vol"] = int(v)
        MUSIC.set_volume(v)
        self.cv.itemconfig(self.music_vol_item, text=f"Громкость мелодии: {int(v)}%")
        self.save_soon()

    def on_welcome_vol(self, v):
        self.cfg["welcome_vol"] = int(v)
        self.cv.itemconfig(self.welcome_vol_item, text=f"Громкость звука приветствия: {int(v)}%")
        self.save_soon()

    def preview_welcome(self):
        """Отпустили ползунок громкости: звук приветствия один раз играет для проверки."""
        kind = self.cfg["welcome_sound"]
        if kind == "off":
            return

        def run():
            try:
                play_welcome(kind, purge=True, volume=self.cfg["welcome_vol"])
            except Exception:
                write_log("sound preview\n" + traceback.format_exc())
        threading.Thread(target=run, daemon=True).start()

    def music_game_started(self, proc):
        """Пока идёт игра, мелодия лаунчера молчит; когда игру закрыли, она возвращается."""
        self._games += 1
        MUSIC.stop()

        def watch():
            try:
                proc.wait()
            except Exception:
                pass
            self.ui(self._music_game_ended)
        threading.Thread(target=watch, daemon=True).start()

    def _music_game_ended(self):
        self._games = max(0, self._games - 1)
        self.music_apply()

    def on_sound(self, i):
        """Выбор звука в настройках: сохраняем и сразу проигрываем для проверки."""
        kind = SOUND_KEYS[i]
        self.cfg["welcome_sound"] = kind
        save_cfg(self.cfg)

        def run():
            try:
                play_welcome(kind, purge=True, volume=self.cfg["welcome_vol"])
            except Exception:
                write_log("sound preview\n" + traceback.format_exc())
        threading.Thread(target=run, daemon=True).start()

    def start_splash(self):
        kind = self.cfg["welcome_sound"]
        snd = sys.platform == "win32" and kind != "off"
        self._plan = self.splash_plan(kind)
        if snd:  # картинка стартует, только когда мелодия уже готова: иначе одно опоздало бы за другим
            self._snd_ready.wait(4.0)
        try:
            sp = tk.Toplevel(self)
            sp.overrideredirect(True)
            sp.configure(bg="#000000")
            sp.geometry(f"{self.winfo_width()}x{self.winfo_height()}+{self.winfo_rootx()}+{self.winfo_rooty()}")
            try:
                sp.attributes("-topmost", True)
            except Exception:
                pass
            cv = tk.Canvas(sp, bg="#000000", highlightthickness=0, cursor="hand2")
            cv.pack(fill="both", expand=True)
            try:
                sp.attributes("-alpha", 0.0)
            except Exception:
                pass
            self._splash = {"win": sp, "cv": cv, "t0": time.monotonic(), "lat": 0.0, "off": 0.0,
                            "ma": None, "sa": None, "final": False}
            self._splash_busy = True
            self._draw_splash(0.0)
            sp.update()
            cv.bind("<Button-1>", self._skip_splash)
            self.bind("<Configure>", self._follow_splash, add="+")
            if snd and self._snd_ready.is_set():
                self._snd_go.set()  # первый кадр готов: пускаем мелодию и сверяем часы по ней
                if self._snd_started.wait(0.3) and self._snd_t0 is not None:
                    self._splash["t0"] = self._snd_t0
                    self._splash["lat"] = self.SND_LATENCY
            self.after(1, self._splash_step)
        except Exception:
            write_log("splash\n" + traceback.format_exc())
            self._splash = None
            self._splash_busy = False
            try:
                self.attributes("-alpha", 1.0)
            except Exception:
                pass

    def _splash_clock(self):
        sp = self._splash
        return max(0.0, time.monotonic() - sp["t0"] - sp["lat"] + sp["off"])

    def _draw_splash(self, el):
        sp, plan = self._splash, self._plan
        cv = sp["cv"]
        cv.delete("all")
        w, h = max(cv.winfo_width(), 2), max(cv.winfo_height(), 2)
        cx, cy = w // 2, h // 2
        bg = "#000000"

        def prog(span):  # плавный (без рывка в начале и конце) прогресс 0..1
            t = max(0.0, min(1.0, (el - span[0]) / span[1]))
            return t * t * (3 - 2 * t)
        kc = prog(plan["cube"])
        top, left, right = cube_polys(cx, cy - 64 + (1 - kc) * 10, 40 + 6 * kc)  # куб чуть вырастает и всплывает
        for poly, col in ((top, COL["accent_l"]), (left, COL["accent"]), (right, COL["accent_d"])):
            cv.create_polygon(flat(poly), fill=mix(bg, col, kc), outline="")
        k = prog(plan["hello"])
        cv.create_text(cx, cy + 18 + (1 - k) * 6, text="Добро пожаловать в", fill=mix(bg, "#b9a8a8", k),
                       font=(FONT, 12))
        k = prog(plan["name"])
        cv.create_text(cx, cy + 56 + (1 - k) * 6, text="Ember Launcher", fill=mix(bg, "#ffffff", k),
                       font=(FONT, 30, "bold"))
        k = prog(plan["ver"])
        cv.create_text(cx, cy + 96, text=f"v{LAUNCHER_VERSION}", fill=mix(bg, COL["muted"], k), font=(FONT, 9))

    def _skip_splash(self, e=None):
        sp = self._splash
        if sp and self._plan:
            el = self._splash_clock()
            if el < self._plan["hold"]:
                sp["off"] += self._plan["hold"] - el  # перескакиваем сразу к растворению

    def _follow_splash(self, e=None):
        sp = self._splash
        if sp and e is not None and e.widget is self:
            try:
                sp["win"].geometry(f"{self.winfo_width()}x{self.winfo_height()}"
                                   f"+{self.winfo_rootx()}+{self.winfo_rooty()}")
            except Exception:
                pass

    def _splash_step(self):
        sp = self._splash
        if not sp:
            return
        try:
            t_frame = time.monotonic()
            plan = self._plan
            el = self._splash_clock()  # время берём у мелодии, а не копим по кадрам: пропущенный кадр не сдвигает картинку
            if el >= plan["total"]:
                sp["win"].destroy()
                self._splash = None
                self._splash_busy = False
                sys.setswitchinterval(0.005)
                self.attributes("-alpha", 1.0)
                return
            if el < plan["hold"]:
                a = ma = ease(el / self.SPLASH_WIN)  # сперва окно проявляется чёрным
            else:  # растворяем заставку, под ней уже готовый интерфейс
                self._splash_busy = False
                a, ma = 1 - ease((el - plan["hold"]) / (plan["total"] - plan["hold"])), 1.0
            if el < plan["anim_end"] or not sp["final"]:  # когда всё проявилось, заново рисовать не нужно
                self._draw_splash(el)
                sp["final"] = el >= plan["anim_end"]
            if ma != sp["ma"]:  # прозрачность окон меняем только когда она правда изменилась
                self.attributes("-alpha", ma)
                sp["ma"] = ma
            if a != sp["sa"]:
                try:
                    sp["win"].attributes("-alpha", a)
                except Exception:
                    pass
                sp["sa"] = a
            self.after(max(1, 16 - int((time.monotonic() - t_frame) * 1000)), self._splash_step)
        except tk.TclError:
            self._splash = None
            self._splash_busy = False

    def bg_broken(self):
        self.bg_failed = True
        self.bg_imgs = {}
        self.show(self.current)

    def apply_bg(self, data, gen, animate):
        if gen != self.bg_gen:
            return
        if self._splash_busy:  # пока идёт заставка, тяжёлую сборку фона откладываем: иначе кадры рвутся
            self.after(80, lambda: self.apply_bg(data, gen, animate))
            return
        new = {}
        try:
            for k, s in data.items():
                img = tk.PhotoImage(width=BW // 2, height=BH // 2)
                img.put(s, to=(0, 0))
                new[k] = img.zoom(2)
        except Exception:
            write_log(traceback.format_exc())
            self.bg_broken()
            return
        cur = self.bg_key()
        old = self.bg_imgs.get(cur)
        self.bg_imgs.update(new)
        if cur not in new:
            return
        if old is None:  # первая картинка для этой страницы: пересобираем её с прозрачными панелями
            self.bg_failed = False
            self.show(self.current)
        elif animate:
            self.wipe(cur, old, new[cur])
        elif self.wipe_key != cur:
            self.cv.itemconfig("bg", image=new[cur])

    def wipe(self, key, old, new):
        """Новый фон «вытирает» старый слева направо: копируем полосы быстрой командой Tk."""
        self.wipe_gen += 1
        gen = self.wipe_gen
        disp = old.copy()
        self._wipe_img, self.wipe_key = disp, key
        self.cv.itemconfig("bg", image=disp)
        n, st = 16, {"f": 0}

        def loop():
            if gen != self.wipe_gen:
                return
            st["f"] += 1
            x = BW if st["f"] >= n else max(2, int(BW * ease(st["f"] / n)))
            try:
                disp.tk.call(str(disp), "copy", str(new), "-from", 0, 0, x, BH, "-to", 0, 0)
            except tk.TclError:
                pass
            if st["f"] < n:
                self.after(18, loop)
                return
            self._wipe_img = self.wipe_key = None
            if self.bg_key() == key:
                self.cv.itemconfig("bg", image=new)
        self.after(18, loop)

    # ── тема: плавный переход цветов ──
    def set_theme(self, k):
        if k == self.cfg["theme"]:
            return
        self.cfg["theme"] = k
        save_cfg(self.cfg)
        self.snow_sync()
        self.tw = {"from": dict(COL), "to": dict(THEMES[k]["col"]), "t": 0.0}
        animate(self, self, self.theme_step)
        self.rebuild_bg(animate=True, quiet=True)

    def theme_step(self):
        tw = self.tw
        tw["t"] = min(1.0, tw["t"] + 1 / 14)
        e = ease(tw["t"])
        new = {k: mix(tw["from"][k], tw["to"][k], e) for k in COL}
        prev = dict(COL)
        COL.update(new)
        self.recolor(prev, new)
        if tw["t"] >= 1.0:
            if self._remap_dup:  # два цвета совпали посреди перехода: надёжнее пересобрать страницу
                self._remap_dup = False
                self.show(self.current)
            for ch in self.look_group:
                ch.refresh_preview()
            return False
        return True

    def recolor(self, prev, new):
        mp = {}
        for k, v in prev.items():
            nv = new[k]
            if v == nv:
                continue
            if mp.get(v, nv) != nv:
                self._remap_dup = True
            mp.setdefault(v, nv)
        self.configure(bg=new["panel"])
        self.stage.configure(bg=new["bg"])
        self.fill.configure(bg=new["bg"])
        self.side.configure(bg=new["panel"])
        self.logo.configure(bg=new["panel"])
        self.ver_label.configure(bg=new["panel"])
        self.cv.configure(bg=new["bg"])
        remap_canvas(self.cv, mp)
        remap_canvas(self.logo, mp)
        remap_canvas(self.ver_label, mp)
        for n in self.navs.values():
            n.draw()
        self.apply_ui_t()
        for w in list(self.page_widgets):
            self.restyle(w)
        if self.alist is not None:
            self.alist.kick()
        for d in list(self.dds):
            d.go()

    @staticmethod
    def restyle(w):
        try:
            if isinstance(w, tk.Entry):
                w.configure(bg=COL["field"], fg=COL["text"], insertbackground=COL["text"],
                            highlightbackground=COL["line"], highlightcolor=COL["accent"])
            elif isinstance(w, tk.Listbox):
                w.configure(bg=COL["field"], fg=COL["text"], selectbackground=COL["accent"])
            elif isinstance(w, tk.Canvas):
                w.configure(bg=COL["field"])
        except tk.TclError:
            pass

    def slide_page(self, skip=(), dx=30, frames=12):
        """Содержимое страницы плавно выезжает; рамки панелей (они часть фона) и пропущенные теги стоят на месте."""
        cv = self.cv
        cv.dtag("pgslide")
        cv.addtag_withtag("pgslide", "page")
        cv.dtag("panel", "pgslide")
        for t in skip:
            cv.dtag(t, "pgslide")
        self.slide_in("pgslide", dx, frames)

    def go_page(self, key):
        """Переход на страницу из меню: новая страница выезжает плавно, как вкладки настроек."""
        same = key == self.current
        self.show(key)
        if not same:
            self.slide_page()

    def slide_in(self, tag, dx=34, frames=12):
        """Содержимое выезжает справа и плавно встаёт на место."""
        if not self.cv.find_withtag(tag):
            return
        self.slide_gen += 1
        gen = self.slide_gen
        self.cv.move(tag, dx, 0)
        st = {"f": 0, "at": float(dx)}

        def loop():
            if gen != self.slide_gen:
                return
            st["f"] += 1
            goal = dx * (1 - ease(st["f"] / frames))
            self.cv.move(tag, goal - st["at"], 0)
            st["at"] = goal
            if st["f"] < frames:
                self.after(16, loop)
        self.after(16, loop)

    # ── помощники для рисования страниц ──
    def text(self, x, y, s, size=10, color=None, bold=False, anchor="nw", tag=None):
        return self.cv.create_text(x, y, text=s, anchor=anchor, fill=color or COL["muted"],
                                   font=(FONT, size, "bold" if bold else "normal"),
                                   tags=("page", tag) if tag else "page")

    def head(self, title, sub):
        self.text(32, 26, title, 22, COL["text"], True)
        self.text(32, 62, sub, 10, COL["muted"])

    def panels(self, key):
        for x1, y1, x2, y2 in PANELS[key]:
            rrect(self.cv, x1, y1, x2, y2, 12 + int(5 * UI["t"]),
                  fill=COL["card"] if (self.bg_failed or key not in self.bg_imgs) else "",
                  outline=mix(COL["line"], COL["accent_d"], .45 * UI["t"]), tags=("page", "panel"))

    def put(self, widget, x, y, w, h, tag=None):
        self.page_widgets.append(widget)
        if tag:
            self.form_widgets.append(widget)
        self.cv.create_window(x, y, window=widget, anchor="nw", width=w, height=h,
                              tags=("page", tag) if tag else "page")

    def show(self, key):
        self.current = key
        for d in list(self.dds):
            d.destroy()
        self.dds, self.open_dd = [], None
        self.mr.detach()
        for w in list(self.page_widgets):
            try:
                w.destroy()
            except Exception:
                pass
        self.page_widgets = []
        self.cv.delete("page")
        if self.opt_job is not None:
            try:
                self.after_cancel(self.opt_job)
            except Exception:
                pass
        self.opt_job = self.oc = self.opt_sub = self.opt_mouse = self.mr_sub = None
        self.opt_drag = False
        self.alist = None
        self.look_group = []
        self.form_widgets = []
        self.status_item = self.prog_fill = self.ram_item = self.mod_list = None
        for k, n in self.navs.items():
            n.set_active(k == key)
        for k, n in getattr(self, "navs2", {}).items():
            n.set_active(k == key)
        bk = self.bg_key()
        img = self._wipe_img if (self.wipe_key == bk and self._wipe_img is not None) else self.bg_imgs.get(bk, "")
        self.cv.itemconfig("bg", image=img)
        getattr(self, "build_" + key)()

    # ── стартовый экран ──
    HOME_GRID = (("mods", "mods", "Моды"), ("mr", "globe", "Modrinth"),
                 ("bedrock", "bedrock", "Bedrock"), ("opt", "bolt", "Оптимизация"),
                 ("lang", "code", "Код игры"), ("account", "user", "Аккаунт"))

    def exit_app(self):
        """Закрытие крестиком стартового меню: окно уничтожаем не из обработчика его же холста (так Tk падал с
        «alloc: invalid block»), а отдельным вызовом после того, как событие мыши полностью обработано."""
        try:
            self.withdraw()
        except tk.TclError:
            pass
        self.after(60, self._exit_now)

    def _exit_now(self):
        try:
            self.destroy()
        except tk.TclError:
            pass

    def home_size(self):
        """Размер сцены сейчас: при новом интерфейсе она уже (нет бокового меню) и выше (есть верхняя панель)."""
        t = UI["t"]
        return BW + int(round(SIDE * (1 - t))), BH + int(round(TOPH * t))

    def home_bg_image(self):
        """Размытый тёмный фон на всё окно: берётся из уже посчитанной картинки темы."""
        small = self._small
        if small is None:
            return None
        sw_, sh_ = self.home_size()
        if self._home_small is small and self._home_bg is not None and getattr(self, "_home_wh", None) == (sw_, sh_):
            return self._home_bg
        blurred, sw, sh = small
        dim = [[(p[0] * .55, p[1] * .55, p[2] * .55) for p in row] for row in blurred]
        data, gw, gh, z = upscale_fill((dim, sw, sh), sw_, sh_, 4)
        self._home_wh = (sw_, sh_)
        img = tk.PhotoImage(width=gw, height=gh)
        img.put(data, to=(0, 0))
        self._home_bg, self._home_small = img.zoom(z), small
        return self._home_bg

    def home_refresh_bg(self):
        """Фон стартового экрана готов позже самого окна: подставляем его, когда он посчитан."""
        try:
            if self.home.find_withtag("hbg"):
                img = self.home_bg_image()
                if img is not None:
                    self.home.itemconfig("hbg", image=img)
        except Exception:
            write_log("home_refresh_bg\n" + traceback.format_exc())

    def build_home(self, rise=True):
        cv, H = self.home, BH
        W, HH = self.home_size()
        cv.delete("all")
        cv.configure(bg=COL["bg"], width=W, height=HH)
        cv.create_image(0, 0, anchor="nw", image=self.home_bg_image() or "", tags="hbg")
        # шапка: название слева, крестик справа
        draw_icon(cv, "logo", 32, 28, 9, None)
        cv.create_text(52, 28, anchor="w", text="EMBER LAUNCHER", fill="#e6e6e6", font=(FONT, 9, "bold"))
        xbox = rrect(cv, W - 46, 12, W - 14, 44, 10, fill=COL["panel"], outline=COL["line"], tags="hx")
        xs = [cv.create_line(W - 36, 22, W - 24, 34, fill="#cfcfcf", width=2, capstyle="round", tags="hx"),
              cv.create_line(W - 24, 22, W - 36, 34, fill="#cfcfcf", width=2, capstyle="round", tags="hx")]

        def x_hover(on):
            cv.itemconfig(xbox, outline=COL["accent"] if on else COL["line"], fill=COL["hover"] if on else COL["panel"])
            for i in xs:
                cv.itemconfig(i, fill=COL["accent_l"] if on else "#cfcfcf")
        cv.tag_bind("hx", "<Enter>", lambda e: x_hover(True))
        cv.tag_bind("hx", "<Leave>", lambda e: x_hover(False))
        cv.tag_bind("hx", "<ButtonRelease-1>", lambda e: self.after(30, self.exit_app))
        # карточка по центру
        cx = W / 2
        x1, x2, y1, y2 = cx - 150, cx + 150, 52, 396
        rrect(cv, x1 - 6, y1 - 6, x2 + 6, y2 + 6, 22, fill="", outline=COL["accent_d"], width=2, tags="hc")
        rrect(cv, x1, y1, x2, y2, 16, fill=COL["panel"], outline=COL["line"], tags="hc")
        rrect(cv, cx - 44, y1, cx + 44, y1 + 4, 2, fill=COL["accent"], outline="", tags="hc")
        draw_icon(cv, "logo", cx, y1 + 40, 19, None, tag="hc")
        cv.create_text(cx, y1 + 82, text="Ember Launcher", fill=COL["text"], font=(FONT, 15, "bold"), tags="hc")
        cv.create_text(cx, y1 + 104, text="Выбери раздел, чтобы начать", fill=COL["muted"], font=(FONT, 8), tags="hc")
        bx, bw_ = x1 + 24, 252
        CButton(cv, bx, y1 + 124, bw_, 40, "ИГРАТЬ", lambda: self.home_go("play"), icon="play", size=12, extra="hc")
        for n, (key, icon, label) in enumerate(self.HOME_GRID):
            gx = bx + (n % 2) * 130
            gy = y1 + 174 + (n // 2) * 42
            CButton(cv, gx, gy, 122, 34, label, lambda k=key: self.home_go(k), icon=icon, primary=False, size=9,
                    extra="hc")
        CButton(cv, bx, y1 + 300, bw_, 34, "Настройки", lambda: self.home_go("settings"), icon="gear",
                primary=False, size=9, extra="hc")
        # соцсети внизу
        cw, cg = 176, 10
        sx = cx - (3 * cw + 2 * cg) / 2
        for n, (icon, title, sub, url) in enumerate((("user", "Discord", "Беседа лаунчера", DISCORD_URL),
                                                     ("bolt", "Telegram", "Канал лаунчера", CHANNEL_TG),
                                                     ("help", "Telegram", "Техподдержка", SUPPORT_TG))):
            HomeChip(cv, sx + n * (cw + cg), 414, cw, 48, icon, title, sub, lambda u=url: webbrowser.open(u))
        cv.create_text(W - 18, H - 8, anchor="se", text=f"v{LAUNCHER_VERSION}", fill="#9a9a9a", font=(FONT, 8))
        dy = (HH - BH) // 2
        if dy:   # сцена выше обычной: всё содержимое опускаем к центру, фон остаётся на месте
            for it in cv.find_all():
                if "hbg" not in cv.gettags(it):
                    cv.move(it, 0, dy)
        if not rise:   # при возврате вся «шторка» сама выезжает снизу, карточке отдельно подниматься не нужно
            return
        # карточка мягко поднимается на место
        cv.move("hc", 0, 20)
        st = {"f": 0, "at": 20.0}

        def loop():
            st["f"] += 1
            goal = 20 * (1 - ease(st["f"] / 14))
            try:
                cv.move("hc", 0, goal - st["at"])
            except tk.TclError:
                return
            st["at"] = goal
            if st["f"] < 14:
                self.after(16, loop)
        self.after(16, loop)

    # куб в меню: при наведении загорается
    def draw_logo(self):
        hv = self.logo_hv
        t = UI["t"]
        for c, cx, cy, k, base in ((self.logo, SIDE // 2, LOGOH // 2, 1.0, mix(COL["panel"], COL["bg"], t)),
                                   (getattr(self, "tlogo", None), 20, 18, .66, COL["panel"])):
            if c is None:
                continue
            c.delete("all")
            if hv > .01:
                for r, al in ((31, .12), (25, .2), (19, .32)):
                    r *= k
                    c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=mix(base, COL["accent"], al * hv), outline="")
            top, left, right = cube_polys(cx, cy, 20 * k)
            c.create_polygon(flat(top), fill=mix(COL["accent_l"], "#ffffff", hv * .55), outline="")
            c.create_polygon(flat(left), fill=mix(COL["accent"], COL["accent_l"], hv * .7), outline="")
            c.create_polygon(flat(right), fill=mix(COL["accent_d"], COL["accent"], hv * .7), outline="")

    def logo_go(self, goal):
        self.logo_hg = goal

        def step():
            self.logo_hv = approach(self.logo_hv, self.logo_hg, .22)
            self.draw_logo()
            return self.logo_hv != self.logo_hg
        animate(self.logo, self._logo_anim, step)

    def _home_slide(self, y0, y1, dur, done):
        """Вся стартовая «шторка» плавно едет по вертикали (по времени, поэтому ровно на любом ПК)."""
        t0 = time.monotonic()

        def loop():
            t = min(1.0, (time.monotonic() - t0) / dur)
            k = t * t * (3 - 2 * t)
            try:
                self.home.place_configure(y=int(y0 + (y1 - y0) * k))
            except tk.TclError:
                return
            if t < 1.0:
                self.after(8, loop)
            else:
                done()
        loop()

    def open_home(self):
        """Клик по кубу: стартовая табличка плавно поднимается снизу."""
        if self._home_busy or self.home.winfo_ismapped():
            return
        if self.open_dd is not None:
            try:
                self.open_dd.close()
            except Exception:
                pass
        self._home_busy = True
        try:
            self.build_home(rise=False)
            hw, hh = self.home_size()
            self.home.place(x=0, y=hh, width=hw, height=hh)
            tk.Misc.lift(self.home)   # у Canvas свой lift() для рисунков, а нужен подъём самого окошка
        except Exception:
            self._home_busy = False
            write_log("open_home\n" + traceback.format_exc())
            return

        def done():
            self._home_busy = False
        self._home_slide(self.home_size()[1], 0, .5, done)

    def home_go(self, key):
        """Выбрана кнопка: вся табличка плавно опускается вниз, и под ней уже открыт нужный раздел."""
        if self._home_busy:
            return
        self._home_busy = True
        self.show(key)   # страница собирается под табличкой, пока та ещё закрывает её

        def done():
            self.home.place_forget()
            self._home_busy = False
        self._home_slide(0, self.home_size()[1], .5, done)

    # ── страница «Играть» ──
    ADD_LABEL = "＋ Добавить аккаунт…"

    def build_play(self):
        self.head("Играть", "Выбери загрузчик и версию")
        self.panels("play")
        self.text(52, 112, "Аккаунт", 9)
        self.text(375, 112, "Версия", 9)
        draw_check(self.cv, 432, 118, 5.5, tags="page")
        self.text(442, 118, "— уже установлена", 8, COL["muted"], anchor="w")
        a = self.active_acc()
        labels = [self.acc_label(x) for x in self.accs()] + [self.ADD_LABEL]
        self.acc_var = tk.StringVar(value=self.acc_label(a))
        Dropdown(self, 52, 130, 309, 34, self.acc_var, labels, search=False,
                 on_pick=lambda v, L=labels: self.on_pick_account(L.index(v)))
        Dropdown(self, 375, 130, 233, 34, self.version, self.version_choices, checked=self.is_installed,
                 allow_custom=True, meta=self.version_meta)
        CButton(self.cv, 616, 130, 68, 34, "Новая", self.pick_newest, primary=False, size=9)
        CSegment(self.cv, 52, 176, 632, 36, [n for _, n in LOADERS],
                 [k for k, _ in LOADERS].index(self.loader), self.set_loader)
        self.build_loader_part()
        if a["type"] == "ely" and time.time() - self.skin_time.get(a["name"], 0) > 60:
            self.fetch_skin(a["name"], force=True)

        self.status_item = self.text(52, 256, self.status.get(), 10, COL["muted"])
        self.cv.create_rectangle(52, 282, 540, 290, fill=COL["field"], outline=COL["line"], tags="page")
        self.prog_fill = self.cv.create_rectangle(52, 282, 52, 290, fill=COL["accent"], outline="", tags="page")
        self.draw_progress()
        CButton(self.cv, 52, 304, 240, 52, "ЗАГРУЗКА…" if self.playing else "ИГРАТЬ", self.play,
                icon="play", size=13, enabled=not self.playing)
        self.draw_skin()
        self.refresh_loader_versions()

    # ── загрузчики ──
    def mods_group(self):
        return MODS_GROUP[self.loader]

    def build_loader_part(self):
        """Подсказка про загрузчик и (для OptiFine) кнопки установки."""
        if self.current != "play":
            return
        self.cv.delete("ldr")
        self.text(52, 217, LOADER_HINTS[self.loader], 8, COL["muted"], tag="ldr")
        if self.active_acc()["type"] == "ely":
            self.text(684, 217, "Ely.by: вход и скин включены", 8, COL["accent_l"], anchor="ne", tag="ldr")
        if self.loader == "optifine":
            CButton(self.cv, 302, 304, 230, 24, "Скачать OptiFine", lambda: webbrowser.open("https://optifine.net/downloads"),
                    primary=False, size=9, extra="ldr")
            CButton(self.cv, 302, 332, 230, 24, "Установить из файла…", self.optifine_install,
                    primary=False, size=9, extra="ldr")

    def set_loader(self, i):
        ld = LOADERS[i][0]
        if ld == self.loader:
            return
        try:
            if self.playing:
                raise RuntimeError("Подожди, пока игра запустится, и только потом меняй загрузчик.")
            self.switch_mods(MODS_GROUP[ld])
        except Exception as e:
            messagebox.showerror("Загрузчик", str(e))
            self.show(self.current)
            return
        self.loader = ld
        self.cfg["loader"] = ld
        save_cfg(self.cfg)
        self.build_loader_part()
        self.refresh_loader_versions()
        if self.current == "mr":  # даём переключателю доехать и пересобираем каталог под новый загрузчик
            self.after(300, lambda: self.show("mr") if self.current == "mr" else None)

    def switch_mods(self, group):
        """Папка mods всегда принадлежит выбранному загрузчику, моды других лежат рядом (mods-<группа>)."""
        old = self.cfg.get("mods_active", "fabric")
        if old == group:
            return
        GAME_DIR.mkdir(parents=True, exist_ok=True)
        if MODS_DIR.exists():
            stash = GAME_DIR / f"mods-{old}"
            stash.mkdir(exist_ok=True)
            for f in list(MODS_DIR.iterdir()):
                if not (stash / f.name).exists():
                    shutil.move(str(f), str(stash / f.name))
            shutil.rmtree(MODS_DIR, ignore_errors=True)
        new = GAME_DIR / f"mods-{group}"
        if new.exists():
            new.rename(MODS_DIR)
        else:
            MODS_DIR.mkdir()
        self.cfg["mods_active"] = group
        save_cfg(self.cfg)

    # ── версии: списки, галочки «установлена» ──
    def vkind(self, v):
        """Вид версии: release, snapshot или old (Beta/Alpha)."""
        t = self.vtypes.get(v)
        if t == "release":
            return "release"
        if t in ("old_beta", "old_alpha"):
            return "old"
        if t == "snapshot":
            return "snapshot"
        return "release" if RELEASE_RE.match(v) else "snapshot"

    def order_versions(self, vs):
        """Релизы первыми, потом снапшоты, потом старые; внутри порядок сохраняется (новые выше)."""
        rank = {"release": 0, "snapshot": 1, "old": 2}
        return sorted(vs, key=lambda v: rank[self.vkind(v)])

    def version_meta(self, v):
        """Подпись и группа для строки списка версий: релизы по линейкам (1.21, 1.20…), остальное отдельно.
        Пока кнопка «Показывать снапшоты и старые версии» выключена, список простой, как раньше."""
        if not self.show_all:
            return {}
        k = self.vkind(v)
        if k == "release":
            m = re.match(r"^(\d+\.\d+)", v)
            return {"kind": k, "group": m.group(1) if m else None}
        if k == "snapshot":
            return {"kind": k, "group": "Снапшоты", "tag": "снапшот", "tcol": "#e0a43a"}
        return {"kind": k, "group": "Старые версии (Beta, Alpha)",
                "tag": "бета" if self.vtypes.get(v) == "old_beta" else "альфа", "tcol": GREY}

    def filter_versions(self):
        if not self.vlist:
            return self.versions
        if self.show_all:
            return self.order_versions([v for v, _ in self.vlist])
        return [v for v, t in self.vlist if t == "release"]

    def version_choices(self):
        if self.loader == "optifine":
            return optifine_mc_versions() or self.versions
        lst = self.lv.get((self.loader, self.show_all)) if self.loader != "vanilla" else None
        if lst:
            return self.order_versions(lst) if self.show_all else lst
        return self.versions

    def strict_list(self):
        if self.loader == "optifine":
            return optifine_mc_versions()
        if self.loader == "vanilla":
            return None
        return self.lv.get((self.loader, self.show_all))

    def apply_loader_versions(self):
        vs = self.version_choices()
        strict = self.strict_list()
        if strict and self.version.get() not in vs:
            self.version.set(vs[0])
        for d in list(self.dds):
            d.refresh()

    def pick_newest(self):
        vs = self.version_choices()
        if vs:
            self.version.set(next((v for v in vs if RELEASE_RE.match(v)), vs[0]))

    def refresh_loader_versions(self):
        ld, allv = self.loader, self.show_all
        if ld in ("vanilla", "optifine") or (ld, allv) in self.lv:
            self.apply_loader_versions()
            return

        def run():
            try:
                vs = list_loader_mc_versions(ld, allv)
            except Exception:
                write_log(f"list_loader_mc_versions {ld}\n" + traceback.format_exc())
                vs = []

            def done():
                if vs:
                    self.lv[(ld, allv)] = vs
                if ld == self.loader and allv == self.show_all:
                    self.apply_loader_versions()
            self.ui(done)
        threading.Thread(target=run, daemon=True).start()

    def installed_ids(self):
        """Папки в versions, где лежит json версии."""
        out = []
        try:
            for p in (GAME_DIR / "versions").iterdir():
                if p.is_dir() and (p / f"{p.name}.json").is_file():
                    out.append(p.name)
        except OSError:
            pass
        return out

    def vanilla_ok(self, ver):
        """Версия установлена целиком: есть json и jar (у версий-надстроек достаточно json)."""
        d = GAME_DIR / "versions" / ver
        if (d / f"{ver}.jar").is_file():
            return (d / f"{ver}.json").is_file()
        try:
            return bool(json.loads((d / f"{ver}.json").read_text(encoding="utf-8")).get("inheritsFrom"))
        except Exception:
            return False

    def is_installed(self, ver):
        """Для зелёной галочки: версия ver установлена для выбранного загрузчика."""
        now = time.monotonic()
        if now - self._inst_cache[0] > 2.0:
            self._inst_cache = (now, self.installed_ids())
        ids = self._inst_cache[1]
        if self.loader == "vanilla":
            return ver in ids and self.vanilla_ok(ver)
        return self.find_loader_id(self.loader, ver, ids) is not None

    def find_loader_id(self, loader, ver, ids=None):
        ids = self.installed_ids() if ids is None else ids
        low = [(i, i.lower()) for i in ids]
        lv = ver.lower()
        if loader == "fabric":
            c = [i for i, l in low if l.startswith("fabric-loader") and l.endswith("-" + lv)]
        elif loader == "quilt":
            c = [i for i, l in low if l.startswith("quilt-loader") and l.endswith("-" + lv)]
        elif loader == "forge":
            c = [i for i, l in low if l.startswith(lv + "-forge")]
        elif loader == "neoforge":
            c = [i for i, l in low if l.startswith("neoforge-" + neo_prefix(ver))]
        elif loader == "optifine":
            c = [i for i, l in low if l.startswith(lv + "-optifine")]
        else:
            c = []
        return max(c, key=lambda s: (vkey(s), s)) if c else None

    def ensure_loader(self, loader, ver, java, cb):
        found = self.find_loader_id(loader, ver)
        if found:
            return found
        name = LOADER_NAMES[loader]
        if loader == "optifine":
            raise RuntimeError(f"OptiFine для {ver} не установлен. Скачай его и поставь кнопкой "
                               "«Установить из файла…» на вкладке «Играть».")
        if loader == "neoforge" and vkey(ver) < (1, 20, 2):
            raise RuntimeError("NeoForge есть только для Minecraft 1.20.2 и новее.")
        self.set_status(f"Ставлю {name}…")
        install_loader(loader, ver, cb, java)
        found = self.find_loader_id(loader, ver)
        if not found:
            raise RuntimeError(f"{name} установился, но я не нашёл его версию. Загляни в launcher.log.")
        return found

    def optifine_install(self):
        f = filedialog.askopenfilename(title="Выбери скачанный OptiFine (.jar)", filetypes=[("OptiFine", "*.jar")])
        if not f:
            return
        ver = self.version.get().strip()
        if ver not in self.installed_ids():
            messagebox.showinfo("OptiFine", f"OptiFine ставится поверх чистой игры. Сначала один раз запусти "
                                            f"Vanilla {ver}, потом повтори.")
            return
        noop = {"setStatus": lambda s: None, "setMax": lambda m: None, "setProgress": lambda v: None}

        def run():
            java = None
            try:
                java = self.find_java(ver, noop)
            except Exception:
                pass

            def go():
                if not java:
                    messagebox.showerror("OptiFine", "Не нашёл Java для установщика.")
                    return
                ensure_profiles()
                self.clipboard_clear()
                self.clipboard_append(str(GAME_DIR))
                messagebox.showinfo("OptiFine", "Сейчас откроется установщик OptiFine.\n\nПуть к папке игры "
                                                "скопирован в буфер обмена: вставь его (Ctrl+V) в поле папки "
                                                "установщика и нажми Install.\n\nПотом выбери OptiFine и версию "
                                                "в списке.")
                subprocess.Popen([java, "-jar", f])
            self.ui(go)
        threading.Thread(target=run, daemon=True).start()

    def on_pick_account(self, i):
        accs = self.accs()
        if i >= len(accs):
            self.show("account")
            return
        self.cfg["active"] = accs[i]["id"]
        save_cfg(self.cfg)
        self.show("play")

    def draw_skin(self):
        """Справа в «Играть» показывает скин выбранного аккаунта Ely.by."""
        if self.current != "play":
            return
        self.cv.delete("skin")
        a = self.active_acc()
        cx, msg = 622, None
        if a["type"] != "ely":
            msg = "Офлайн-аккаунт:\nскина нет"
        else:
            fig = self.skin_fig(a["name"])
            if fig:
                ent = self.skin_3d(a["name"])
                if ent:   # 3D-скин: тяни мышью, чтобы крутить
                    self.sk_cur = ent
                    ent[2].configure(data=base64.b64encode(ent[1].png(self.sk_ang)))
                    self.cv.create_image(cx, 256, anchor="n", image=ent[2], tags=("page", "skin", "skin3d"))
                    self.cv.tag_bind("skin3d", "<ButtonPress-1>", self.sk_press)
                    self.cv.tag_bind("skin3d", "<B1-Motion>", self.sk_drag)
                    self.cv.tag_bind("skin3d", "<ButtonRelease-1>", self.sk_release)
                    self.cv.tag_bind("skin3d", "<Enter>", lambda e: self.cv.configure(cursor="fleur"))
                    self.cv.tag_bind("skin3d", "<Leave>", lambda e: self.cv.configure(cursor=""))
                    self.cv.create_text(cx, 446, text="Тяни, чтобы покрутить", fill=COL["off"], font=(FONT, 8),
                                        tags=("page", "skin"))
                else:
                    self.cv.create_image(cx, 256, anchor="n", image=fig, tags=("page", "skin"))
                self.cv.create_text(cx, 428, text=short(a["name"], 14), fill=COL["text"],
                                    font=(FONT, 10, "bold"), tags=("page", "skin"))
            elif a["name"] in self.skin_raw:
                msg = f"У {short(a['name'], 12)}\nнет скина на Ely.by"
            else:
                msg = "Загружаю скин…"
        if msg:
            self.cv.create_text(cx, 336, text=msg, fill=COL["muted"], font=(FONT, 9), justify="center",
                                tags=("page", "skin"))

    # ── 3D-скин ──
    def skin_3d(self, name):
        """(исходник, модель, картинка) для 3D-вида; None, если не получилось — тогда рисуется плоский скин."""
        raw = self.skin_raw.get(name)
        if raw is None:
            return None
        ent = self.skin3d_cache.get(name)
        if ent is None or ent[0] is not raw:
            try:
                model = Skin3D(raw)
                ent = (raw, model, tk.PhotoImage(data=base64.b64encode(model.png(0.0))))
            except Exception:
                write_log("skin_3d\n" + traceback.format_exc())
                return None
            self.skin3d_cache[name] = ent
        return ent

    def sk_render(self):
        if self.sk_cur and self.cv.find_withtag("skin3d"):
            try:
                self.sk_cur[2].configure(data=base64.b64encode(self.sk_cur[1].png(self.sk_ang)))
            except tk.TclError:
                pass

    def sk_press(self, e):
        if self.sk_job:
            self.after_cancel(self.sk_job)
            self.sk_job = None
        self.sk_x0, self.sk_a0, self.sk_last, self.sk_t, self.sk_vel = e.x, self.sk_ang, (e.x, time.monotonic()), 0.0, 0.0

    def sk_drag(self, e):
        now = time.monotonic()
        self.sk_ang = (self.sk_a0 + (e.x - self.sk_x0) * .02) % (2 * math.pi)
        lx, lt = self.sk_last
        if now - lt > .001:
            self.sk_vel = .6 * self.sk_vel + .4 * ((e.x - lx) * .02 / (now - lt))
            self.sk_last = (e.x, now)
        if now - self.sk_t > .025:   # не чаще ~40 раз в секунду, чтобы не тормозило
            self.sk_t = now
            self.sk_render()

    def sk_release(self, e):
        self.sk_render()
        if abs(self.sk_vel) < .8:
            return
        self.sk_vel = max(-9.0, min(9.0, self.sk_vel))

        def spin():   # после броска скин ещё немного крутится и плавно замедляется
            self.sk_job = None
            if self.current != "play" or abs(self.sk_vel) < .25:
                return
            self.sk_ang = (self.sk_ang + self.sk_vel * .03) % (2 * math.pi)
            self.sk_vel *= .93
            self.sk_render()
            self.sk_job = self.after(30, spin)
        self.sk_job = self.after(30, spin)

    # ── аккаунты и скины ──
    def accs(self):
        return self.cfg["accounts"]

    def active_acc(self):
        for a in self.accs():
            if a["id"] == self.cfg.get("active"):
                return a
        return self.accs()[0]

    @staticmethod
    def acc_label(a):
        return f"{a['name']}  ·  {'Ely.by' if a['type'] == 'ely' else 'офлайн'}"

    def fetch_skin(self, name, force=False):
        if name in self.skin_pending or (name in self.skin_raw and not force):
            return
        self.skin_pending.add(name)
        self.skin_time[name] = time.time()

        def run():
            data = None
            for url in SKIN_URLS:
                try:
                    r = requests.get(url.format(requests.utils.quote(name)), timeout=15)
                    if r.status_code == 200 and r.content[:4] == b"\x89PNG":
                        data = r.content
                        break
                except Exception:
                    pass

            def done():
                self.skin_pending.discard(name)
                raw = None
                if data:
                    try:
                        raw = tk.PhotoImage(data=base64.b64encode(data))
                    except Exception:
                        write_log(traceback.format_exc())
                if raw is not None or not (force and self.skin_raw.get(name)):
                    self.skin_raw[name] = raw
                for k in [k for k in self.skin_figs if k[0] == name]:
                    del self.skin_figs[k]
                self.skin_heads.pop(name, None)
                self.on_skin(name)
            self.ui(done)
        threading.Thread(target=run, daemon=True).start()

    def on_skin(self, name):
        if self.current == "play" and self.active_acc().get("name") == name:
            self.draw_skin()
        elif self.current == "account" and self.alist is not None:
            self.alist.kick()

    def skin_fig(self, name, z=5):
        raw = self.skin_raw.get(name)
        if raw is None:
            if name not in self.skin_raw:
                self.fetch_skin(name)
            return None
        if (name, z) not in self.skin_figs:
            try:
                self.skin_figs[(name, z)] = build_figure(raw, z)
            except Exception:
                write_log(traceback.format_exc())
                self.skin_raw[name] = None
                return None
        return self.skin_figs[(name, z)]

    def skin_head(self, name):
        if name in self.skin_heads:
            return self.skin_heads[name]
        raw = self.skin_raw.get(name)
        if raw is None:
            if name not in self.skin_raw:
                self.fetch_skin(name)
            return None
        try:
            self.skin_heads[name] = build_head(raw, 4)
        except Exception:
            write_log(traceback.format_exc())
            return None
        return self.skin_heads[name]

    # ── страница «Моды» ──
    def switch_mods_tab(self, i):
        self.mods_tab = i
        self.after(260, self.redraw_mods)

    def redraw_mods(self):
        if self.current != "mods":
            return
        self.show("mods")
        self.slide_page(skip=(self.mods_seg.tag,))

    def build_mods(self):
        pk = self.mods_tab == 1
        if pk:
            self.head("Ресурспаки", "Папка ресурспаков игры")
        else:
            self.head("Моды", f"Папка модов для загрузчика: {LOADER_NAMES[self.loader]}")
        self.mods_seg = CSegment(self.cv, 464, 24, 240, 34, ["Моды", "Ресурспаки"], self.mods_tab,
                                 self.switch_mods_tab)
        self.panels("mods")
        self.mod_list = ModList(self, 644, 244, "pack" if pk else "mod")
        self.put(self.mod_list, 46, 108, 644, 244)
        if pk:
            self.text(52, 367, "Включить ресурспак можно в самой игре: Настройки → Ресурспаки", 9, COL["muted"])
            CButton(self.cv, 32, 406, 116, 32, "Добавить", self.add_packs, icon="plus", size=9)
            CButton(self.cv, 156, 406, 108, 32, "Удалить", self.del_packs, icon="trash", primary=False, size=9)
            CButton(self.cv, 272, 406, 100, 32, "Папка", lambda: self.open_dir(RP_DIR), icon="folder",
                    primary=False, size=9)
            CButton(self.cv, 380, 406, 176, 32, "Найти на Modrinth", self.find_packs, icon="globe",
                    primary=False, size=9)
            return
        # подсказка по значкам, как на странице Modrinth
        lx = 52
        for col, label in ((GREEN, "Обновление не требуется"), (BLUE, "Можно обновить"), (GREY, "Нет на Modrinth")):
            self.cv.create_oval(lx, 367, lx + 10, 377, fill=col, outline="", tags="page")
            t = self.text(lx + 16, 372, label, 9, COL["muted"], anchor="w")
            lx = self.cv.bbox(t)[2] + 26
        CButton(self.cv, 32, 406, 116, 32, "Добавить", self.add_mods, icon="plus", size=9)
        CButton(self.cv, 156, 406, 108, 32, "Удалить", self.del_mods, icon="trash", primary=False, size=9)
        CButton(self.cv, 272, 406, 100, 32, "Папка", lambda: self.open_dir(MODS_DIR), icon="folder", primary=False, size=9)
        CButton(self.cv, 380, 406, 136, 32, "Обновить всё", self.update_mods, icon="bolt", primary=False, size=9)
        self.text(704, 422, "", 9, COL["muted"], anchor="e", tag="updst")
        self.check_updates()

    # ── страница «Bedrock» ──
    def build_bedrock(self):
        self.head("Bedrock", "Запуск установленной Minecraft Bedrock Edition и импорт аддонов")
        self.panels("bedrock")
        win = sys.platform.startswith("win")
        ok = win and bedrock_installed()
        if not win:
            msg, col = "Bedrock Edition для ПК работает только в Windows", COL["muted"]
        elif ok:
            msg, col = "Bedrock найден на этом компьютере", GREEN
        else:
            msg, col = "Bedrock не найден: сначала установи игру", COL["muted"]
        self.text(52, 116, msg, 11, col, True)
        self.text(52, 146, "Игру нужно купить и установить официально (Microsoft Store или minecraft.net).\n"
                           "Лаунчер её не скачивает: он только запускает уже установленную копию.", 9)
        CButton(self.cv, 52, 204, 240, 52, "ЗАПУСТИТЬ BEDROCK", self.play_bedrock, icon="play", size=13, enabled=ok)
        CButton(self.cv, 304, 204, 190, 52, "Скачать игру", lambda: webbrowser.open(BEDROCK_STORE_URL),
                icon="globe", primary=False, size=10)
        self.text(52, 284, "Аддоны, миры и ресурспаки", 11, COL["text"], True)
        CButton(self.cv, 52, 314, 200, 36, "Импорт файла…", self.bedrock_import, icon="plus", size=9, enabled=ok)
        CButton(self.cv, 260, 314, 170, 36, "Папка игры", self.bedrock_open_dir, icon="folder",
                primary=False, size=9, enabled=ok)
        self.text(52, 366, "Подходят файлы .mcpack, .mcaddon, .mcworld и .mctemplate.\n"
                           "Файл откроется в самой игре, и она сама его импортирует.", 9)

    def play_bedrock(self):
        try:
            os.startfile("minecraft:")  # noqa  протокол, который регистрирует установленная игра
        except Exception as e:
            write_log(f"Bedrock: не удалось запустить: {e!r}")
            messagebox.showerror("Bedrock", "Не удалось запустить игру. Проверь, что она установлена, "
                                            "и открой её один раз из Microsoft Store.")

    def bedrock_import(self):
        files = filedialog.askopenfilenames(
            title="Выбери аддон, мир или ресурспак",
            filetypes=[("Файлы Bedrock", " ".join(BEDROCK_EXTS)), ("Все файлы", "*")])
        for f in files:
            try:
                os.startfile(f)  # noqa  Windows передаст файл Minecraft, он его импортирует
            except Exception as e:
                write_log(f"Bedrock: не удалось открыть {f}: {e!r}")
                messagebox.showerror("Bedrock", f"Не удалось открыть файл:\n{Path(f).name}")
                break

    def bedrock_open_dir(self):
        d = bedrock_dir()
        if d is None:
            messagebox.showinfo("Bedrock", "Папка игры ещё не создана: запусти Bedrock хотя бы один раз.")
        else:
            open_path(d)

    # ── страница «Код игры» ──
    def build_lang(self):
        self.head("Код игры", "На каком языке написан Minecraft")
        self.panels("lang")
        grp = self.look_group
        CChoice(self.cv, 52, 118, 316, 140, "Java", lambda c, x1, y1, x2, y2, tags: prev_lang(c, x1, y1, x2, y2, tags, "java"),
                lambda: True, lambda: None, grp)
        CChoice(self.cv, 380, 118, 304, 140, "Rust", lambda c, x1, y1, x2, y2, tags: prev_lang(c, x1, y1, x2, y2, tags, "rust"),
                lambda: False, self.pick_rust, grp)
        self.text(52, 266, "Сейчас игра запускается на Java. Rust появится в будущих обновлениях.", 9, COL["muted"])
        self.cv.create_line(52, 292, 684, 292, fill=COL["line"], tags="page")
        self.text(52, 302, "Какая Java запускает игру", 9)
        self.text(380, 302, "Флаги запуска (JVM)", 9)
        self.java_var = tk.StringVar(value=dict(JAVA_MODES)[self.cfg["java_mode"]])
        Dropdown(self, 52, 322, 316, 34, self.java_var, [l for _, l in JAVA_MODES], search=False, rows=8,
                 on_pick=self.on_java_pick, prefer_up=True)
        self.preset_var = tk.StringVar(value=dict(JVM_PRESETS)[self.cfg["jvm_preset"]])
        Dropdown(self, 380, 322, 304, 34, self.preset_var, [l for _, l in JVM_PRESETS], search=False,
                 on_pick=self.on_preset_pick, prefer_up=True)
        self.set_java_info(self.java_info_text())
        self.console_var = tk.BooleanVar(value=self.cfg["java_console"])
        CCheck(self.cv, 52, 408, "Показывать консоль игры (java.exe)", self.console_var, self.on_console)
        CButton(self.cv, 524, 402, 160, 30, "Скачать Temurin", self.download_temurin, primary=False, size=9)

    def pick_rust(self):
        messagebox.showerror("Rust", "Будет добавлен в будущих обновлениях")

    def temurin_target(self):
        """Какую Temurin скачивать / использовать при текущем выборе."""
        mode = self.cfg["java_mode"]
        if mode.startswith("temurin") and mode != "temurin":
            return int(mode[len("temurin"):])
        ver = self.version.get().strip()
        return lts_for(self.java_major(ver) or major_guess(ver))

    def java_info_text(self):
        mode = self.cfg["java_mode"]
        if mode == "auto":
            return "Java подбирается автоматически под версию игры (скачивается с серверов Mojang)."
        if mode == "system":
            p = shutil.which("javaw") or shutil.which("java")
            return ("Найдена Java в системе: " + short(p, 60)) if p else "Java в системе не найдена."
        if mode == "custom":
            p = self.cfg["java_custom"]
            return ("Выбран файл: " + short(p, 70)) if p else "Файл Java не выбран."
        major = self.temurin_target()
        return f"Temurin {major}: " + ("уже скачана." if temurin_exe(major)
                                       else "скачается при первом запуске (около 50 МБ).")

    def set_java_info(self, text):
        if self.current != "lang":
            return
        self.cv.delete("jinfo")
        self.text(52, 366, text, 8, COL["muted"], tag="jinfo")

    def on_java_pick(self, label):
        key = next((k for k, l in JAVA_MODES if l == label), "auto")
        if key == "custom":
            f = filedialog.askopenfilename(title="Выбери java.exe или javaw.exe",
                                           filetypes=[("Java", ("java.exe", "javaw.exe", "java")), ("Все файлы", "*")])
            if not f:
                self.java_var.set(dict(JAVA_MODES)[self.cfg["java_mode"]])
                return
            self.cfg["java_custom"] = f
        self.cfg["java_mode"] = key
        save_cfg(self.cfg)
        self.set_java_info(self.java_info_text())

    def on_preset_pick(self, label):
        self.cfg["jvm_preset"] = next((k for k, l in JVM_PRESETS if l == label), "none")
        save_cfg(self.cfg)

    def on_console(self):
        self.cfg["java_console"] = bool(self.console_var.get())
        save_cfg(self.cfg)

    def download_temurin(self):
        if getattr(self, "_java_dl", False):
            return
        major = self.temurin_target()
        self._java_dl = True

        def status(t):
            self.ui(lambda: self.set_java_info(t))

        def run():
            try:
                ensure_temurin(major, status)
                self.ui(lambda: self.set_java_info(f"Temurin {major}: готово, Java скачана."))
            except Exception as e:
                write_log("temurin\n" + traceback.format_exc())
                msg = "Не удалось скачать Java: " + str(e)[:60]
                self.ui(lambda: self.set_java_info(msg))
            finally:
                self._java_dl = False
        threading.Thread(target=run, daemon=True).start()

    # ── страница Modrinth ──
    def mr_intro(self):
        if self.mr.kind == "resourcepack":
            return "Ресурспаки · зелёная галочка: пак можно установить"
        if self.mods_group() == "none":
            return "Выбери загрузчик справа вверху, чтобы искать моды"
        return f"Моды для {LOADER_NAMES[self.loader]} · зелёная галочка: мод можно установить"

    def mr_say(self):
        if self.current == "mr" and self.mr_sub is not None:
            try:
                self.cv.itemconfig(self.mr_sub, text=self.mr.msg)
            except tk.TclError:
                pass

    def set_mr_kind(self, i):
        self.mr.set_kind(i)
        self.after(260, lambda: self.show("mr") if self.current == "mr" else None)

    def build_mr(self):
        mr = self.mr
        self.text(32, 26, "Modrinth", 22, COL["text"], True)
        self.mr_sub = self.text(32, 62, mr.msg or self.mr_intro(), 10, COL["muted"])
        self.panels("mr")
        CSegment(self.cv, 176, 22, 196, 34, ["Моды", "Ресурспаки"], 0 if mr.kind == "mod" else 1, self.set_mr_kind)
        if mr.kind == "mod":
            order = ["fabric", "quilt", "forge", "neoforge"]
            idx = order.index(self.loader) if self.loader in order else -1
            keys = [k for k, _ in LOADERS]
            CSegment(self.cv, 394, 22, 310, 34, ["Fabric", "Quilt", "Forge", "NeoForge"], idx,
                     lambda i: self.set_loader(keys.index(order[i])))
        self.mr_q.set(mr.query)
        ent = make_entry(self.cv, self.mr_q)
        self.put(ent, 46, 112, 242, 34)
        ent.bind("<Return>", lambda e: mr.do_search(self.mr_q.get()))
        ent.bind("<KeyRelease>", lambda e: mr.type_search(self.mr_q.get()))
        CButton(self.cv, 296, 112, 64, 34, "Найти", lambda: mr.do_search(self.mr_q.get()), size=9)
        Dropdown(self, 368, 112, 130, 34, self.version, self.version_choices, checked=self.is_installed,
                 allow_custom=True, meta=self.version_meta, on_pick=lambda v: mr.on_version())
        self.mr_sort_var.set(MR_SORTS[mr.sort][0])
        Dropdown(self, 506, 112, 184, 34, self.mr_sort_var, [n for n, _ in MR_SORTS], search=False,
                 on_pick=mr.on_sort)
        c = tk.Canvas(self.cv, width=mr.W, height=mr.H, bg=COL["field"], highlightthickness=0)
        self.put(c, 46, 156, mr.W, mr.H)
        self.mr_only_var.set(mr.only)
        CCheck(self.cv, 46, 444, "Только совместимые", self.mr_only_var, command=lambda: mr.set_only(self.mr_only_var.get()))
        for x, col, label in ((250, GREEN, "Можно установить"), (410, RED, "Нет для этой версии"),
                              (580, BLUE, "Обновить")):
            self.cv.create_oval(x, 451, x + 14, 465, fill=col, outline="", tags="page")
            self.text(x + 22, 458, label, 9, COL["muted"], anchor="w")
        mr.attach(c)

    # ── страница «Настройки» ──
    def build_settings(self):
        tab = self.set_tab
        self.text(32, 26, "Настройки", 22, COL["text"], True)
        self.text(32, 62, ["Память, Java и список версий", "Тема лаунчера и фон", "Мелодия и звуки",
                           "Помощь и связь с нами"][tab], 10, COL["muted"])
        CSegment(self.cv, 344, 24, 360, 34, ["Игра", "Оформление", "Звук", "Поддержка"], tab, self.switch_tab)
        CButton(self.cv, 302, 24, 34, 34, "", self.open_guide, icon="help", primary=False, size=9)
        CButton(self.cv, 260, 24, 34, 34, "", self.open_changelog, icon="update", primary=False, size=9)
        self.panels(self.bg_key())
        mark = max(self.cv.find_all() or (0,))
        if tab == 0:
            self.build_game_tab()
        elif tab == 1:
            self.build_look()
        elif tab == 2:
            self.build_sound()
        else:
            self.build_support()
        for it in self.cv.find_all():
            if it > mark:
                self.cv.addtag_withtag("tabc", it)

    def switch_tab(self, i):
        self.set_tab = i
        self.after(260, self.redraw_settings)

    def redraw_settings(self):
        if self.current != "settings":
            return
        self.show("settings")
        self.slide_in("tabc")
        key = self.bg_key()  # у вкладок разные панели в фоне
        if key in self.bg_imgs:
            self.cv.itemconfig("bg", image=self.bg_imgs[key])

    def build_game_tab(self):
        self.text(52, 112, "Язык интерфейса", 9)
        self.lang_var = tk.StringVar(value=dict(LANGS)[LANG])
        Dropdown(self, 52, 130, 240, 34, self.lang_var, [n for _, n in LANGS], search=False, on_pick=self.set_lang)
        CCheck(self.cv, 316, 124, "Новое стартовое меню", self.new_menu, command=self.on_new_menu)
        CCheck(self.cv, 316, 150, "Новый интерфейс", self.new_ui, command=self.on_new_ui)
        self.ram_item = self.text(52, 180, f"Оперативная память: {self.ram.get()} ГБ", 9)
        CSlider(self.cv, 52, 218, 632, 1, 16, self.ram,
                lambda v: self.cv.itemconfig(self.ram_item, text=f"Оперативная память: {v} ГБ"))
        self.text(52, 246, "Доп. аргументы Java", 9)
        self.put(make_entry(self.cv, self.jvm), 52, 264, 632, 34)
        CCheck(self.cv, 52, 308, "Закрывать лаунчер после запуска игры", self.close_on_start)
        CCheck(self.cv, 52, 331, "Показывать снапшоты и старые версии (Alpha, Beta)", self.snap_var,
               command=self.on_snap)
        CCheck(self.cv, 52, 354, "Скины Ely.by на серверах", self.ely_skins)
        CButton(self.cv, 52, 384, 170, 34, "Папка игры", lambda: self.open_dir(GAME_DIR), icon="folder",
                primary=False)
        self.text(236, 395, str(GAME_DIR), 8, COL["muted"])

    # ── вкладка «Звук» ──
    def build_sound(self):
        self.text(52, 112, "Фоновая мелодия", 9)
        CCheck(self.cv, 52, 134, "Мелодия в лаунчере", self.music_on, command=self.on_music_toggle)
        self.music_vol_item = self.text(52, 172, f"Громкость мелодии: {self.music_vol.get()}%", 9)
        CSlider(self.cv, 52, 208, 220, 0, 100, self.music_vol, self.on_music_vol)
        if find_music() is None:
            self.text(300, 200, "Файл мелодии не найден. Положи ember_music.mp3 рядом с лаунчером.", 8, RED)
        self.cv.create_line(52, 246, 684, 246, fill=COL["line"], tags="page")
        self.text(52, 262, "Звук приветствия", 9)
        CSegment(self.cv, 52, 284, 632, 30, [lb for _, lb in WELCOME_SOUNDS],
                 SOUND_KEYS.index(self.cfg["welcome_sound"]), self.on_sound)
        self.welcome_vol_item = self.text(52, 334, f"Громкость звука приветствия: {self.welcome_vol.get()}%", 9)
        sl = CSlider(self.cv, 52, 370, 220, 0, 100, self.welcome_vol, self.on_welcome_vol)
        self.cv.tag_bind(sl.tag, "<ButtonRelease-1>", lambda e: self.preview_welcome(), add="+")

    # ── поддержка ──
    def build_support(self):
        self.text(52, 112, "Связь", 9)
        items = [
            ("globe", "Telegram-канал", "Основной канал лаунчера: новости, обновления и релизы.", CHANNEL_TG),
            ("help", "Telegram-помощь", "Помощь по лаунчеру, вопросы и сообщения об ошибках.", SUPPORT_TG),
            ("user", "Discord", "Беседа лаунчера: общение, вопросы и находки.", DISCORD_URL),
        ]
        for n, (icon, title, sub, url) in enumerate(items):
            y = 134 + n * 80
            rrect(self.cv, 52, y, 684, y + 68, 12, fill=COL["field"], outline=COL["line"], tags="page")
            self.cv.create_oval(70, y + 14, 110, y + 54, fill=COL["accent"], outline="", tags="page")
            draw_icon(self.cv, icon, 90, y + 34, 9, "#ffffff", tag="page")
            self.text(126, y + 12, title, 13, COL["text"], True)
            self.text(126, y + 38, sub, 9, COL["muted"])
            CButton(self.cv, 544, y + 17, 124, 34, "Открыть", lambda u=url: webbrowser.open(u), primary=True, size=10)

    def set_lang(self, name):
        code = next((c for c, n in LANGS if n == name), "ru")
        if code == self.cfg.get("lang"):
            return
        self.cfg["lang"] = code
        save_cfg(self.cfg)
        set_language(code)
        for n in self.navs.values():
            n.draw()
        self.show(self.current)
        self.slide_in("page", 26, 10)

    def apply_ui_t(self):
        """Красит боковую панель и рисует рамку страницы под текущую степень нового интерфейса (0..1)."""
        t = UI["t"]
        side = mix(COL["panel"], COL["bg"], t)
        for w in (self.side, self.logo, self.ver_label):
            w.configure(bg=side)
        self.draw_logo()
        for n in self.navs.values():
            n.draw()
        self.top.configure(bg=COL["bg"])
        for w in (self.tlogo, self.tinner, self.tver):
            w.configure(bg=COL["panel"])
        self.tver.delete("all")
        self.tver.create_text(32, 11, text="Ember Launcher", fill=COL["off"], font=(FONT, 7))
        self.tver.create_text(32, 25, text=f"v{LAUNCHER_VERSION}", fill=COL["muted"], font=(FONT, 9, "bold"))
        self.draw_top()
        for n in self.navs2.values():
            n.draw()
        cv = self.cv
        cv.delete("frame")
        if t > .01:   # мягкая красная рамка вокруг страницы, как у карточки стартового меню
            bg = COL["bg"]
            rrect(cv, 7, 7, BW - 7, BH - 7, 20, fill="", outline=mix(bg, COL["accent_d"], t), width=2, tags="frame")
            cv.tag_raise("frame", "bg")

    def draw_top(self):
        """Верхняя панель — скруглённая капсула с тонким красноватым контуром."""
        c = self.top
        c.delete("cap")
        w, h = c.winfo_width(), c.winfo_height()
        if h < 32 or w < 60:
            return
        # верхний край на y=2: кнопки (tinner) начинаются с y=4 и закрывают всё, что ниже, поэтому линия должна быть выше
        rrect(c, 6, 2, w - 6, h - 4, 18, fill=COL["panel"], outline=mix(COL["line"], COL["accent_d"], .55), tags="cap")
        lo, hi = mix(COL["line"], COL["accent_d"], .55), COL["accent"]   # по краям сливается с контуром панели
        n, xa0, xb0 = 60, 60, w - 60   # тонкая линия по верхнему краю: яркая только в середине
        for i in range(n):
            k = 1 - abs((i + .5) / n * 2 - 1)
            x1, x2 = xa0 + (xb0 - xa0) * i / n, xa0 + (xb0 - xa0) * (i + 1) / n + 1
            c.create_rectangle(x1, 2, x2, 3, fill=mix(lo, hi, k ** 1.6), outline="", tags="cap")   # ровно по контуру
            c.create_rectangle(x1, 3, x2, 4, fill=mix(COL["panel"], hi, .5 * k ** 1.6), outline="", tags="cap")   # мягкое свечение под ней
        c.tag_lower("cap")

    def layout_ui(self, t):
        """Раскладка по степени t: боковое меню сжимается, сверху вырастает панель, сцена и окно подстраиваются."""
        sw, th = int(round(SIDE * (1 - t))), int(round(TOPH * t))
        if sw > 1:
            self.side.configure(width=sw)
            if not self.side.winfo_manager():
                self.side.pack(side="left", fill="y", before=self.cv)
        else:
            self.side.pack_forget()
        if th > 1:
            self.top.configure(height=th)
            if not self.top.winfo_manager():
                self.top.pack(side="top", fill="x", before=self.side if self.side.winfo_manager() else self.cv)
        else:
            self.top.pack_forget()
        self.stage.place_configure(width=BW + sw, height=BH + th)

    def fit_window(self, t_prev, t):
        """Окно растёт и сжимается вместе с панелью сверху (развёрнутое окно не трогаем)."""
        self.minsize(SIDE + BW, BH + int(round(TOPH * t)))
        d = int(round(TOPH * t)) - int(round(TOPH * t_prev))
        if d and self.state() == "normal":
            self.geometry(f"{self.winfo_width()}x{max(BH, self.winfo_height() + d)}")

    def freeze_widgets(self):
        """На время смены интерфейса прячет настоящие виджеты страницы, а вместо них рисует на холсте их рамку
        (и текст поля), чтобы линии и надпись не пропадали. Страница потом пересобирается и всё встаёт на место."""
        cv = self.cv
        for it in cv.find_withtag("page"):
            if cv.type(it) != "window":
                continue
            try:
                x, y = cv.coords(it)[:2]
                w, h = int(float(cv.itemcget(it, "width"))), int(float(cv.itemcget(it, "height")))
                wd = cv.nametowidget(cv.itemcget(it, "window"))
                if isinstance(wd, (tk.Entry, tk.Listbox, tk.Canvas)):
                    cv.create_rectangle(x, y, x + w - 1, y + h - 1, fill=COL["field"], outline=COL["line"], tags="page")
                    if isinstance(wd, tk.Entry):
                        cv.create_text(x + 6, y + h / 2, text=wd.get(), anchor="w", fill=COL["text"],
                                       font=(FONT, 11), tags="page")
                cv.itemconfigure(it, state="hidden")
            except (tk.TclError, KeyError, ValueError):
                pass

    def on_new_ui(self):
        on = bool(self.new_ui.get())
        self.cfg["new_ui"] = on
        save_cfg(self.cfg)
        self._ui_gen += 1
        gen, t0, a = self._ui_gen, time.monotonic(), UI["t"]
        b = 1.0 if on else 0.0
        dur = .7
        # настоящие виджеты на холсте (поле «Доп. аргументы Java» и т. п.) не успевают за сменой раскладки и
        # «улетают»: на время перехода они заменяются нарисованной копией
        self.freeze_widgets()

        def loop():
            if gen != self._ui_gen:
                return
            k = min(1.0, (time.monotonic() - t0) / dur)
            k = k * k * (3 - 2 * k)
            prev, UI["t"] = UI["t"], a + (b - a) * k
            try:
                self.apply_ui_t()
                self.layout_ui(UI["t"])
                self.fit_window(prev, UI["t"])
            except tk.TclError:
                return
            if k < 1.0:
                self.after(16, loop)
            else:   # в конце пересобираем страницу, чтобы панели и кнопки приняли новую форму
                self.after(60, lambda: gen == self._ui_gen and self.show(self.current))
        loop()

    def on_new_menu(self):
        on = bool(self.new_menu.get())
        self.cfg["new_menu"] = on
        save_cfg(self.cfg)
        self.logo.configure(cursor="hand2" if on else "")
        self.tlogo.configure(cursor="hand2" if on else "")

    def on_snap(self):
        self.show_all = bool(self.snap_var.get())
        self.cfg["show_all"] = self.show_all
        save_cfg(self.cfg)
        self.versions = self.filter_versions()
        self.refresh_loader_versions()

    # ── оформление: тема и фон ──
    def custom_thumb(self, w, h):
        """Уменьшенная копия своей картинки для плитки (или None)."""
        path = self.cfg["bg_custom"]
        if not path or not Path(path).is_file():
            return None
        if self.bg_thumb[0] == (path, w, h):
            return self.bg_thumb[1]
        try:
            rows = load_custom_pixels(path, self, THEMES[self.cfg["theme"]]["bgc"])
            img = tk.PhotoImage(master=self, width=w, height=h)
            img.put(rows_to_tk(thumb_rows(rows, w, h)), to=(0, 0))
        except Exception:
            write_log("thumb\n" + traceback.format_exc())
            return None
        self.bg_thumb = ((path, w, h), img)
        return img

    def build_look(self):
        grp = self.look_group
        self.text(52, 112, "Тема", 9)
        for n, k in enumerate(("default", "dark", "superdark", "light", "newyear")):
            th = THEMES[k]
            CChoice(self.cv, 52 + n * 129, 130, 116, 60, th["name"],
                    lambda c, x1, y1, x2, y2, tags, th=th: prev_theme(c, x1, y1, x2, y2, tags, th),
                    lambda k=k: self.cfg["theme"] == k, lambda k=k: self.set_theme(k), grp)
        self.text(52, 204, "Фон", 9)
        for n, (k, name) in enumerate(BACKGROUNDS):
            tx, ty = 52 + (n % 5) * 129, 224 + (n // 5) * 66
            if k == "custom":
                thumb = self.custom_thumb(110, 36)
                pv = (lambda c, x1, y1, x2, y2, tags, t=thumb:
                      prev_bg(c, x1, y1, x2, y2, tags, "custom", THEMES[self.cfg["theme"]], t))
                label = "Свой фон" if thumb else "Свой фон…"
            else:
                pv = (lambda c, x1, y1, x2, y2, tags, k=k:
                      prev_bg(c, x1, y1, x2, y2, tags, k, THEMES[self.cfg["theme"]]))
                label = name
            CChoice(self.cv, tx, ty, 116, 58, label, pv, lambda k=k: self.cfg["bg"] == k,
                    lambda k=k: self.pick_bg(k), grp)
        self.dim_item = self.text(52, 360, f"Затемнение своего фона: {self.dim_var.get()}%", 9)
        CSlider(self.cv, 52, 392, 632, 0, 80, self.dim_var, self.on_dim)
        CButton(self.cv, 452, 356, 112, 24, "Выбрать файл…", self.pick_custom_bg, primary=False, size=8)
        CButton(self.cv, 572, 356, 112, 24, "Удалить фон", self.remove_custom_bg, icon="trash", primary=False, size=8,
                enabled=bool(self.cfg["bg_custom"]))
        hint = ("Свой фон: PNG, GIF, JPG, WebP. Картинка подгоняется под окно без искажений." if Image is not None
                else "Свой фон: PNG или GIF. Для JPG и WebP поставь Pillow: pip install pillow")
        self.text(52, 412, hint, 8, COL["muted"])

    def pick_bg(self, k):
        if k == "custom" and not (self.cfg["bg_custom"] and Path(self.cfg["bg_custom"]).is_file()):
            self.pick_custom_bg()
            return
        self.set_bg(k)

    def pick_custom_bg(self):
        types = ([("Картинки", "*.png *.gif *.jpg *.jpeg *.webp *.bmp")] if Image is not None
                 else [("Картинки PNG и GIF", "*.png *.gif")]) + [("Все файлы", "*.*")]
        f = filedialog.askopenfilename(title="Выбери картинку для фона", filetypes=types)
        if f:
            self.set_bg("custom", f)

    def remove_custom_bg(self):
        """Убирает свою картинку из настроек; если она была выбрана, возвращает стандартный фон."""
        if not self.cfg["bg_custom"]:
            return
        was_custom = self.cfg["bg"] == "custom"
        self.cfg["bg_custom"] = ""
        if was_custom:
            self.cfg["bg"] = "claws"
            self.rebuild_bg(animate=True)
        save_cfg(self.cfg)
        self.bg_thumb = (None, None)
        if self.current == "settings" and self.set_tab == 1:
            self.show("settings")
        else:
            for ch in self.look_group:
                ch.go()

    def set_bg(self, kind, path=None):
        prev = (self.cfg["bg"], self.cfg["bg_custom"])
        self.cfg["bg"] = kind
        if path:
            self.cfg["bg_custom"] = path
        if not self.rebuild_bg(animate=True):
            self.cfg["bg"], self.cfg["bg_custom"] = prev
            return
        save_cfg(self.cfg)
        self.bg_thumb = (None, None)
        for ch in self.look_group:
            ch.go()
        if kind == "custom" and path:  # плитка получает превью новой картинки
            self.after(50, lambda: self.current == "settings" and self.set_tab == 1 and self.show("settings"))

    def on_dim(self, v):
        try:
            self.cv.itemconfig(self.dim_item, text=f"Затемнение своего фона: {v}%")
        except (tk.TclError, AttributeError):
            pass
        if self.dim_job is not None:
            try:
                self.after_cancel(self.dim_job)
            except Exception:
                pass
        self.dim_job = self.after(450, self.apply_dim)

    def apply_dim(self):
        self.dim_job = None
        self.cfg["bg_dim"] = int(self.dim_var.get())
        save_cfg(self.cfg)
        if self.cfg["bg"] == "custom":
            self.rebuild_bg(animate=False, quiet=True)

    # ── страница «Оптимизация» ──
    def fabric_versions(self):
        out = [v for v in self.versions if self.vkind(v) == "release" and re.match(r"^1\.(\d+)", v)
               and int(re.match(r"^1\.(\d+)", v).group(1)) >= 14]
        cur = self.opt_ver.get()
        if cur and cur not in out:
            out.insert(0, cur)
        return out

    def build_opt(self):
        self.opt_msg_text = self.opt_intro()
        self.text(32, 26, "Оптимизация", 22, COL["text"], True)
        self.opt_sub = self.text(32, 62, self.opt_msg_text, 10, COL["muted"])
        self.panels("opt")
        Dropdown(self, 464, 28, 220, 34, self.opt_ver, self.fabric_versions, checked=self.is_installed,
                 allow_custom=True, meta=self.version_meta, on_pick=lambda v: self.opt_check(v))
        c = self.oc = tk.Canvas(self.cv, width=OW, height=OH, bg=COL["field"], highlightthickness=0)
        self.put(c, 46, 112, OW, OH)
        c.bind("<Motion>", lambda e: setattr(self, "opt_mouse", (e.x, e.y)))
        c.bind("<Leave>", lambda e: setattr(self, "opt_mouse", None))
        c.bind("<MouseWheel>", self.opt_wheel)
        c.bind("<Button-4>", self.opt_wheel)
        c.bind("<Button-5>", self.opt_wheel)
        c.bind("<ButtonPress-1>", self.opt_press)
        c.bind("<B1-Motion>", self.opt_dragmove)
        c.bind("<ButtonRelease-1>", self.opt_click)
        self.opt_scan()
        for s, _, _ in CATALOG:
            self.opt_tog[s] = 1.0 if self.opt_on.get(s) else 0.0
            self.opt_hov[s] = self.opt_chov[s] = 0.0
            self.opt_col[s] = self.opt_color(s)
        self.opt_scroll = self.opt_target = 0.0
        self.opt_t0 = time.monotonic()
        # легенда
        for x, col, label in ((46, GREEN, "Поддерживается"), (196, RED, "Не поддерживается"),
                              (372, BLUE, "Можно обновить")):
            self.cv.create_oval(x, 451, x + 14, 465, fill=col, outline="", tags="page")
            self.text(x + 22, 458, label, 9, COL["muted"], anchor="w")
        CButton(self.cv, 520, 444, 164, 30, "Обновить все", self.opt_update_all, primary=False, size=9)
        self.opt_check(self.opt_ver.get())
        self.opt_tick()

    def opt_say(self, text):
        self.opt_msg_text = text

        def f():
            if self.opt_sub is not None:
                try:
                    self.cv.itemconfig(self.opt_sub, text=text)
                except Exception:
                    pass
        self.ui(f)

    def opt_max(self):
        return max(0.0, len(CATALOG) * RH + 12 - OH)

    def opt_key(self, slug):
        g = self.mods_group()
        return slug if g == "fabric" else f"{g}:{slug}"

    def opt_info(self, slug):
        return self.cfg["opt_mods"].get(self.opt_key(slug))

    def opt_loaders(self):
        return MR_LOADERS.get(self.loader, ["fabric"])

    def opt_intro(self):
        if self.mods_group() == "none":
            return "Для Vanilla и OptiFine моды не нужны. Выбери Fabric, Quilt, Forge или NeoForge в «Играть»."
        return f"Загрузчик: {LOADER_NAMES[self.loader]} (меняется в «Играть»). Переключатель включает и выключает мод."

    def opt_scan(self):
        """Смотрит в папку mods: какие моды из каталога стоят и включены."""
        changed = False
        for slug, _, _ in CATALOG:
            info = self.opt_info(slug)
            on = inst = False
            if info:
                on = (MODS_DIR / info["file"]).exists()
                inst = on or (MODS_DIR / (info["file"] + ".disabled")).exists()
                if not inst:
                    del self.cfg["opt_mods"][self.opt_key(slug)]
                    changed = True
            self.opt_on[slug], self.opt_inst[slug] = on, inst
        if changed:
            save_cfg(self.cfg)

    def opt_kind(self, slug):
        st = self.opt_st[slug]
        if st["busy"] or st["status"] == "loading":
            return "busy"
        if st["status"] == "error":
            return "error"
        if st["status"] == "unsupported":
            return "unsupported"
        info = self.opt_info(slug)
        if info and self.opt_inst.get(slug) and st["latest"] and info.get("id") != st["latest"]["id"]:
            return "update"
        return "ok"

    def opt_color(self, slug):
        return {"ok": GREEN, "unsupported": RED, "update": BLUE}.get(self.opt_kind(slug), GREY)

    def opt_vtext(self, slug):
        st, info = self.opt_st[slug], self.opt_info(slug)
        k = self.opt_kind(slug)
        if k == "update":
            return f"{short(info.get('ver', '?'))} → {short(st['latest']['version_number'])}"
        if info and self.opt_inst.get(slug):
            return short(info.get("ver", ""))
        if k == "ok" and st["latest"]:
            return short(st["latest"]["version_number"])
        return ""

    def opt_label(self, slug, mc):
        k, st = self.opt_kind(slug), self.opt_st[slug]
        if k == "update":
            return "Обновить до " + short(st["latest"]["version_number"], 18)
        if k == "unsupported":
            if self.mods_group() == "none":
                return "Моды не работают в Vanilla и OptiFine"
            return f"Не поддерживается на {mc} ({LOADER_NAMES[self.loader]})"
        if k == "error":
            return "Нет связи — нажми, чтобы повторить"
        if k == "busy":
            return "Подожди…"
        return "Поддерживается" if self.opt_inst.get(slug) else "Поддерживается — включи, чтобы установить"

    def opt_check(self, mc, force=False):
        """Спрашивает у Modrinth, какие моды есть под выбранную версию игры."""
        mc = mc.strip()
        self.opt_gen += 1
        gen = self.opt_gen
        todo = []
        loaders = self.opt_loaders()
        lk = "/".join(loaders)
        if self.mods_group() == "none":
            for slug, _, _ in CATALOG:
                self.opt_st[slug]["status"], self.opt_st[slug]["latest"] = "unsupported", None
            return
        for slug, _, _ in CATALOG:
            st = self.opt_st[slug]
            hit = self.opt_cache.get((slug, mc, lk))
            if hit and not force:
                st["status"], st["latest"] = hit
            else:
                st["status"], st["latest"] = "loading", None
                todo.append(slug)
        if not todo:
            return

        def one(slug):
            try:
                v = mr_pick(mr_versions(slug, mc, loaders))
                res = ("ok", v) if v else ("unsupported", None)
                self.opt_cache[(slug, mc, lk)] = res
            except Exception:
                write_log(f"opt_check {slug} {mc}\n" + traceback.format_exc())
                res = ("error", None)
            if gen == self.opt_gen:
                self.opt_st[slug]["status"], self.opt_st[slug]["latest"] = res

        def run():
            with ThreadPoolExecutor(6) as ex:
                list(ex.map(one, todo))
        threading.Thread(target=run, daemon=True).start()

    def opt_toggle(self, slug):
        st = self.opt_st[slug]
        name = next(n for s, n, _ in CATALOG if s == slug)
        mc = self.opt_ver.get()
        if st["busy"]:
            return
        info = self.opt_info(slug)
        if info and self.opt_inst.get(slug):
            f, fd = MODS_DIR / info["file"], MODS_DIR / (info["file"] + ".disabled")
            try:
                if f.exists():
                    f.rename(fd)
                    self.opt_say(f"{name}: выключен")
                else:
                    fd.rename(f)
                    self.opt_say(f"{name}: включён")
            except OSError as e:
                self.opt_say(f"{name}: не получилось ({e}). Закрой игру и повтори.")
            self.opt_scan()
            return
        if st["status"] == "loading":
            self.opt_say("Подожди, ещё проверяю версии…")
        elif st["status"] == "error":
            self.opt_say("Нет связи с Modrinth. Нажми на серый кружок, чтобы повторить.")
        elif st["status"] != "ok":
            self.opt_say(f"{name}: под {mc} этого мода нет")
        else:
            self.opt_run(slug)

    def opt_run(self, slug):
        st = self.opt_st[slug]
        if st["busy"] or not st["latest"]:
            return
        st["busy"] = True
        st["want"] = None if self.opt_inst.get(slug) else True
        threading.Thread(target=self._opt_install, args=(slug, self.opt_ver.get()), daemon=True).start()

    def opt_update_all(self):
        todo = [s for s, _, _ in CATALOG if self.opt_kind(s) == "update"]
        if not todo:
            self.opt_say("Всё, что установлено, уже актуально")
            return
        for s in todo:
            self.opt_st[s]["busy"] = True

        def run():
            mc = self.opt_ver.get()
            for s in todo:
                self._opt_install(s, mc)
        threading.Thread(target=run, daemon=True).start()

    def _opt_install(self, slug, mc):
        st = self.opt_st[slug]
        name = next(n for s, n, _ in CATALOG if s == slug)
        latest = st["latest"]
        try:
            self.opt_say(f"{name}: скачиваю…")
            old = self.opt_info(slug)
            was_off = bool(old and not (MODS_DIR / old["file"]).exists()
                           and (MODS_DIR / (old["file"] + ".disabled")).exists())
            fname = mr_download(latest, MODS_DIR)
            mr_install_deps(latest, mc, {latest.get("project_id")}, self.cfg, self.opt_loaders())
            if old and old["file"] != fname:
                for p in (MODS_DIR / old["file"], MODS_DIR / (old["file"] + ".disabled")):
                    p.unlink(missing_ok=True)
            if was_off and (MODS_DIR / fname).exists():
                (MODS_DIR / fname).rename(MODS_DIR / (fname + ".disabled"))
            self.cfg["opt_mods"][self.opt_key(slug)] = {"file": fname, "id": latest["id"],
                                          "ver": latest["version_number"], "mc": mc}
            save_cfg(self.cfg)
            self.opt_say(f"{name}: готово ({short(latest['version_number'], 24)})")
        except Exception as e:
            write_log(f"opt_install {slug}\n" + traceback.format_exc())
            self.opt_say(f"{name}: ошибка — {e}")
        finally:
            st["busy"], st["want"] = False, None
            self.ui(self.opt_scan)

    # мышь
    def opt_hit(self, m):
        if not m:
            return -1, None
        x, y = m
        i = int((y + self.opt_scroll - 6) // RH)
        if not 0 <= i < len(CATALOG):
            return -1, None
        if x <= 76:
            return i, "tog"
        if abs(x - (OW - 46)) <= 16:
            return i, "dot"
        return i, "row"

    def opt_wheel(self, e):
        if getattr(e, "num", 0) == 4:
            step = -1
        elif getattr(e, "num", 0) == 5:
            step = 1
        else:
            step = -e.delta / 120 if abs(e.delta) >= 120 else (-0.4 if e.delta > 0 else 0.4)
        self.opt_target = max(0.0, min(self.opt_max(), self.opt_target + step * RH * 1.4))

    def opt_press(self, e):
        self.opt_drag = e.x >= OW - 16 and self.opt_max() > 0
        if self.opt_drag:
            self.opt_dragmove(e)

    def opt_dragmove(self, e):
        if self.opt_drag:
            self.opt_target = self.opt_scroll = max(0.0, min(self.opt_max(), e.y / OH * self.opt_max()))

    def opt_click(self, e):
        if self.opt_drag:
            self.opt_drag = False
            return
        hr, zone = self.opt_hit((e.x, e.y))
        if hr < 0:
            return
        slug = CATALOG[hr][0]
        if zone == "tog":
            self.opt_toggle(slug)
        elif zone == "dot":
            k = self.opt_kind(slug)
            if k == "update":
                self.opt_run(slug)
            elif k == "error":
                self.opt_check(self.opt_ver.get(), force=True)

    # анимация: один цикл ~50 кадров/с, всё плавно подтягивается к целевому значению
    def opt_tick(self):
        c = self.oc
        try:
            if c is None or not c.winfo_exists():
                return
        except Exception:
            return
        self.opt_target = max(0.0, min(self.opt_max(), self.opt_target))
        d = self.opt_target - self.opt_scroll
        self.opt_scroll = self.opt_target if abs(d) < 0.4 else self.opt_scroll + d * 0.22
        hr, zone = self.opt_hit(self.opt_mouse)
        for i, (slug, _, _) in enumerate(CATALOG):
            self.opt_hov[slug] += ((1.0 if i == hr else 0.0) - self.opt_hov[slug]) * 0.25
            self.opt_chov[slug] += ((1.0 if i == hr and zone == "dot" else 0.0) - self.opt_chov[slug]) * 0.3
            st = self.opt_st[slug]
            want = st["want"] if st["want"] is not None else self.opt_on.get(slug, False)
            self.opt_tog[slug] += ((1.0 if want else 0.0) - self.opt_tog[slug]) * 0.2
            self.opt_col[slug] = mix(self.opt_col[slug], self.opt_color(slug), 0.2)
        cur = ""
        if hr >= 0 and (zone == "tog" or (zone == "dot" and self.opt_kind(CATALOG[hr][0]) in ("update", "error"))):
            cur = "hand2"
        try:
            c.configure(cursor=cur)
            self.opt_draw()
        except Exception:
            write_log(traceback.format_exc())
            return
        self.opt_job = self.after(20, self.opt_tick)

    def opt_draw(self):
        c = self.oc
        c.delete("all")
        now = time.monotonic() - self.opt_t0
        mc = self.opt_ver.get()
        for i, (slug, name, desc) in enumerate(CATALOG):
            y = i * RH + 6 - self.opt_scroll
            if y > OH or y + RH < 0:
                continue
            a = ease((now - min(i, 9) * 0.05) / 0.4)  # плавное появление строк
            dx = (1 - a) * 40

            def fade(col, a=a):
                return mix(COL["field"], col, a)
            hov, h = self.opt_hov[slug], RH - 6
            st = self.opt_st[slug]
            dim = st["status"] == "unsupported" and not self.opt_inst.get(slug)
            rowbg = fade(mix(COL["card"], COL["hover"], hov))
            rrect(c, 6 + dx, y, OW - 16 + dx, y + h, 8, fill=rowbg,
                  outline=fade(mix(COL["line"], COL["accent_d"], hov)))
            # переключатель
            tx, ty, t = 20 + dx, y + h / 2 - 11, self.opt_tog[slug]
            track = mix(COL["off"], COL["accent"], t)
            if dim:
                track = mix(track, COL["field"], .5)
            rrect(c, tx, ty, tx + 44, ty + 22, 11, fill=fade(track), outline="")
            kx = tx + 11 + 22 * t
            c.create_oval(kx - 8, ty + 3, kx + 8, ty + 19, fill=fade(mix("#bfb2b2", "#ffffff", t)), outline="")
            # названия
            c.create_text(tx + 60, y + h / 2 - 9, anchor="w", text=name, font=(FONT, 11, "bold"),
                          fill=fade(COL["muted"] if dim else COL["text"]))
            c.create_text(tx + 60, y + h / 2 + 10, anchor="w", text=desc, font=(FONT, 8), fill=fade(COL["muted"]))
            # кружок состояния
            cx, cy, col = OW - 46 + dx, y + h / 2, self.opt_col[slug]
            kind, ch = self.opt_kind(slug), self.opt_chov[slug]
            r = 12 + 2 * ch
            if kind == "busy":
                c.create_oval(cx - r, cy - r, cx + r, cy + r, outline=fade(COL["line"]), width=3)
                c.create_arc(cx - r, cy - r, cx + r, cy + r, start=(-now * 320) % 360, extent=110,
                             style="arc", outline=fade(COL["accent_l"]), width=3)
            else:
                if kind == "update":
                    p = 0.5 + 0.5 * math.sin(now * 4)
                    rr = r + 3 + 3 * p
                    c.create_oval(cx - rr, cy - rr, cx + rr, cy + rr, width=2,
                                  outline=mix(rowbg, col, 0.25 + 0.6 * (1 - p)))
                c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=fade(col),
                              outline=fade(mix(col, "#ffffff", .25)))
                g = fade("#ffffff")
                if kind == "ok":
                    c.create_line(cx - 5, cy, cx - 1.5, cy + 4, cx + 5, cy - 4, fill=g, width=2)
                elif kind == "unsupported":
                    c.create_line(cx - 4, cy - 4, cx + 4, cy + 4, fill=g, width=2)
                    c.create_line(cx - 4, cy + 4, cx + 4, cy - 4, fill=g, width=2)
                elif kind == "update":
                    c.create_line(cx, cy + 5, cx, cy - 5, fill=g, width=2)
                    c.create_line(cx - 4, cy - 1, cx, cy - 5, cx + 4, cy - 1, fill=g, width=2)
                else:
                    c.create_text(cx, cy, text="!", fill=g, font=(FONT, 11, "bold"))
            vt = self.opt_vtext(slug)
            if vt:
                c.create_text(cx - 28, cy, anchor="e", text=vt, fill=fade(COL["muted"]), font=(FONT, 8))
            if ch > 0.04:  # подсказка при наведении на кружок
                label = self.opt_label(slug, mc)
                w, x2 = len(label) * 6.4 + 18, cx - 22
                rrect(c, x2 - w, cy - 12, x2, cy + 12, 7, fill=mix(rowbg, COL["panel"], ch),
                      outline=mix(rowbg, col, ch))
                c.create_text(x2 - w / 2, cy, text=label, fill=mix(rowbg, COL["text"], ch), font=(FONT, 8, "bold"))
        mx = self.opt_max()
        if mx > 0:  # полоса прокрутки
            th = max(34, OH * OH / (mx + OH))
            ty = (OH - th) * (self.opt_scroll / mx)
            rrect(c, OW - 9, ty + 2, OW - 4, ty + th - 2, 2, fill=COL["accent"] if self.opt_drag else COL["line"],
                  outline="")

    # ── страница «Аккаунт» ──
    def build_account(self):
        self.head("Аккаунты", "Добавляй несколько аккаунтов и переключайся между ними")
        self.panels("account")
        self.text(52, 112, f"Мои аккаунты: {len(self.accs())}", 9)
        self.alist = AccountList(self, 300, 292)
        self.put(self.alist, 52, 132, 300, 292)
        self.cv.create_line(372, 116, 372, 420, fill=COL["line"], tags="page")
        self.text(392, 112, "Добавить аккаунт", 9)
        CSegment(self.cv, 392, 132, 292, 36, ["Офлайн", "Ely.by"], 0 if self.acc_add == "offline" else 1,
                 self.set_add_mode)
        self.build_form()

    def set_add_mode(self, i):
        self.acc_add = ("offline", "ely")[i]
        self.acc_msg = ""
        self.build_form()

    def build_form(self):
        for w in self.form_widgets:
            try:
                w.destroy()
            except Exception:
                pass
        self.page_widgets = [w for w in self.page_widgets if w not in self.form_widgets]
        self.form_widgets = []
        self.cv.delete("form")
        T = "form"
        if self.acc_add == "offline":
            self.text(392, 188, "Ник", 9, tag=T)
            self.put(make_entry(self.cv, self.acc_nick), 392, 206, 292, 34, tag=T)
            CButton(self.cv, 392, 256, 150, 38, "Добавить", self.add_offline, icon="plus", extra=T)
            my = 306
            hint = "Офлайн-аккаунт работает без входа.\nСкин в нём не отображается."
        else:
            self.text(392, 188, "Ник или e-mail на Ely.by", 9, tag=T)
            self.put(make_entry(self.cv, self.acc_user), 392, 206, 292, 34, tag=T)
            self.text(392, 250, "Пароль", 9, tag=T)
            self.put(make_entry(self.cv, self.acc_pass, show="•"), 392, 268, 292, 34, tag=T)
            CButton(self.cv, 392, 318, 150, 38, "Войти", self.ely_login, extra=T)
            CButton(self.cv, 552, 318, 132, 38, "Регистрация",
                    lambda: webbrowser.open("https://account.ely.by/register"), primary=False, extra=T)
            my = 366
            hint = "Скин видно в одиночной игре и на серверах\nс поддержкой Ely.by."
        if self.acc_msg:
            self.cv.create_text(392, my, anchor="nw", width=292, text=self.acc_msg, fill=COL["accent_l"],
                                font=(FONT, 10), tags=("page", T))
        self.cv.create_text(392, 400, anchor="nw", text=hint, fill=COL["muted"],
                            font=(FONT, 8), tags=("page", T))

    def add_account(self, acc):
        self.accs().append(acc)
        self.cfg["active"] = acc["id"]
        save_cfg(self.cfg)

    def add_offline(self):
        name = self.acc_nick.get().strip()
        if not re.fullmatch(r"[A-Za-z0-9_]{3,16}", name):
            self.acc_msg = "Ник: от 3 до 16 символов, латиница, цифры и _."
        elif any(a["type"] == "offline" and a["name"].lower() == name.lower() for a in self.accs()):
            self.acc_msg = "Такой офлайн-аккаунт уже есть."
        else:
            self.add_account({"id": uuid.uuid4().hex[:8], "type": "offline", "name": name})
            self.acc_nick.set("")
            self.acc_msg = ""
            self.show("account")
            return
        self.build_form()

    def pick_account(self, aid):
        self.cfg["active"] = aid
        save_cfg(self.cfg)
        if self.alist is not None:
            self.alist.kick()

    def remove_account(self, aid):
        accs = self.accs()
        if len(accs) <= 1:
            messagebox.showinfo("Аккаунты", "Должен остаться хотя бы один аккаунт.")
            return
        a = next(x for x in accs if x["id"] == aid)
        if not messagebox.askyesno("Удалить аккаунт", f"Удалить аккаунт {a['name']}?"):
            return
        accs.remove(a)
        if self.cfg["active"] == aid:
            self.cfg["active"] = accs[0]["id"]
        save_cfg(self.cfg)
        self.show("account")

    def client_token(self):
        if not self.cfg.get("client_token"):
            self.cfg["client_token"] = uuid.uuid4().hex
            save_cfg(self.cfg)
        return self.cfg["client_token"]

    def ely_login(self):
        user, pw = self.acc_user.get().strip(), self.acc_pass.get()
        if not user or not pw:
            self.acc_msg = "Введи ник или e-mail и пароль."
            self.build_form()
            return
        self.acc_msg = "Вхожу…"
        token = self.client_token()
        self.build_form()
        threading.Thread(target=self._login_thread, args=(user, pw, token), daemon=True).start()

    def _login_thread(self, user, pw, token):
        msg, ely = "", None
        try:
            data = ely_request("/authenticate", {"username": user, "password": pw,
                                                 "clientToken": token, "requestUser": False})
            prof = data["selectedProfile"]
            ely = {"accessToken": data["accessToken"], "uuid": prof["id"], "name": prof["name"]}
        except Exception as e:
            msg = str(e) or type(e).__name__

        def done():
            self.acc_msg = msg
            if ely:
                old = next((a for a in self.accs() if a["type"] == "ely" and a.get("uuid") == ely["uuid"]), None)
                if old:
                    old.update(ely)
                    self.cfg["active"] = old["id"]
                    save_cfg(self.cfg)
                else:
                    self.add_account({"id": uuid.uuid4().hex[:8], "type": "ely", **ely})
                self.acc_pass.set("")
                self.acc_user.set("")
                self.acc_msg = ""
                self.fetch_skin(ely["name"], force=True)
            if self.current == "account":
                self.show("account")
        self.ui(done)

    # ── моды ──
    def refresh_mods(self):
        if self.mod_list is None:
            return
        self.mod_list.refresh()
        if self.mod_list.kind == "mod":
            self.check_updates()

    def find_packs(self):
        self.mr.set_kind(1)
        self.show("mr")

    def add_packs(self):
        files = filedialog.askopenfilenames(title="Выбери ресурспаки", filetypes=[("Ресурспаки (.zip)", "*.zip")])
        if files:
            RP_DIR.mkdir(parents=True, exist_ok=True)
            for f in files:
                shutil.copy(f, RP_DIR)
            if self.mod_list is not None:
                self.mod_list.refresh()

    def del_packs(self):
        if self.mod_list is not None:
            self.delete_packs(self.mod_list.selected_names())

    def delete_packs(self, sel):
        if sel and messagebox.askyesno("Удалить", f"Удалить выбранные ресурспаки: {len(sel)} шт.?"):
            for name in sel:
                path = RP_DIR / name
                try:
                    if path.is_dir():
                        shutil.rmtree(path)
                    else:
                        path.unlink(missing_ok=True)
                except OSError as e:
                    write_log(f"ресурспак {name}: не удалось удалить: {e!r}")
            if self.mod_list is not None:
                self.mod_list.refresh()

    def add_mods(self):
        files = filedialog.askopenfilenames(title="Выбери моды", filetypes=[("Моды (.jar)", "*.jar")])
        if files:
            MODS_DIR.mkdir(parents=True, exist_ok=True)
            for f in files:
                shutil.copy(f, MODS_DIR)
            self.refresh_mods()

    def del_mods(self):
        if self.mod_list is None:
            return
        self.delete_mods(self.mod_list.selected_names())

    # ── обновление модов (по хэшам файлов через Modrinth) ──
    def upd_msg(self, text):
        def go():
            try:
                self.cv.itemconfig("updst", text=text)
            except Exception:
                pass
        self.ui(go)

    def kick_list(self):
        if self.mod_list is not None:
            try:
                self.mod_list.kick()
            except Exception:
                pass

    def mods_sig(self):
        try:
            return tuple((f.name, f.stat().st_size) for f in sorted(MODS_DIR.glob("*.jar"))) if MODS_DIR.exists() else ()
        except OSError:
            return ()

    def check_updates(self, force=False):
        """В фоне узнаёт у Modrinth, какие моды можно обновить; результат рисуется на карточках."""
        if self.upd_checking or self._upd_busy:
            return
        sig = self.mods_sig()
        if not force and sig == self._upd_sig and time.monotonic() - self._upd_t < 300:
            return
        self.upd_checking = True
        if not self._upd_keep:
            self.upd_msg("Проверяю обновления…")
        self.kick_list()
        threading.Thread(target=self._upd_check, args=(sig,), daemon=True).start()

    def _upd_check(self, sig):
        try:
            mc = self.version.get().strip()
            loaders = MR_LOADERS.get(self.loader, ["fabric"])
            files = {}
            for f in sorted(MODS_DIR.glob("*.jar")) if MODS_DIR.exists() else []:
                try:
                    stt = f.stat()
                except OSError:
                    continue
                key = (f.name, stt.st_size, stt.st_mtime_ns)
                hx = self._hash_cache.get(key)
                if not hx:
                    h = hashlib.sha1()
                    with f.open("rb") as fh:
                        for chunk in iter(lambda: fh.read(65536), b""):
                            h.update(chunk)
                    hx = self._hash_cache[key] = h.hexdigest()
                files[hx] = f.name
            state, vers = {name: "none" for name in files.values()}, {}
            if files:
                r = requests.post(f"{MR_API}/version_files/update", headers=MR_HEADERS, timeout=40,
                                  json={"hashes": list(files), "algorithm": "sha1", "loaders": loaders,
                                        "game_versions": [mc]})
                r.raise_for_status()
                for old_hash, ver in r.json().items():
                    name = files.get(old_hash)
                    vf = ver.get("files") or []
                    prim = next((x for x in vf if x.get("primary")), vf[0] if vf else None)
                    if not name or not prim:
                        continue
                    if (ver.get("version_type") == "alpha" or (prim.get("hashes") or {}).get("sha1") == old_hash
                            or prim["filename"] == name):
                        state[name] = "ok"  # уже последняя версия
                    else:
                        state[name], vers[name] = "update", ver
            self.ui(lambda: self._upd_apply(state, vers, sig, True))
        except Exception:
            write_log("mods update check\n" + traceback.format_exc())
            self.ui(lambda: self._upd_apply({}, {}, None, False))

    def _upd_apply(self, state, vers, sig, ok):
        self.upd_checking = False
        keep, self._upd_keep = self._upd_keep, False
        self.upd_state, self.upd_ver = state, vers
        if ok:
            self._upd_sig, self._upd_t = sig, time.monotonic()
        if not keep:
            n = sum(1 for v in state.values() if v == "update")
            self.upd_msg("Не удалось проверить обновления: нет связи с Modrinth." if not ok
                         else f"Можно обновить: {n}" if n else "Обновление не требуется")
        self.kick_list()

    def update_mods(self):
        """Кнопка «Обновить всё»: показывает, что найдено, и после согласия обновляет."""
        if self._upd_busy:
            return
        if self.upd_checking:
            self.upd_msg("Проверяю обновления…")
            return
        found = [(f, self.upd_ver[f]) for f, s in self.upd_state.items() if s == "update" and f in self.upd_ver]
        if not found:
            self.check_updates(force=True)
            return
        names = [f"{old} → {(next((x for x in v['files'] if x.get('primary')), v['files'][0]))['filename']}"
                 for old, v in found]
        shown = "\n".join(names[:8]) + (f", ещё {len(names) - 8}" if len(names) > 8 else "")
        if messagebox.askyesno("Обновить моды", f"Найдены обновления: {len(found)}\n\n{shown}\n\n"
                               "Старые файлы будут заменены новыми. Моды не с Modrinth не трогаем."):
            self._upd_start(found)

    def update_one(self, name):
        """Маленькая кнопка «Обновить» на карточке мода."""
        ver = self.upd_ver.get(name)
        if ver and not self._upd_busy and not self.upd_checking:
            self._upd_start([(name, ver)])

    def _upd_start(self, found):
        self._upd_busy = True
        for old, _ in found:
            self.upd_state[old] = "busy"
        self.kick_list()
        threading.Thread(target=self._upd_run, args=(found,), daemon=True).start()

    def _upd_run(self, found):
        mc = self.version.get().strip()
        loaders = MR_LOADERS.get(self.loader, ["fabric"])
        done = 0
        try:
            for i, (old, ver) in enumerate(found, 1):
                self.upd_msg(f"Обновляю: {i}/{len(found)}")
                try:
                    new = mr_download(ver, MODS_DIR)
                    try:
                        mr_install_deps(ver, mc, set(), self.cfg, loaders)
                    except Exception:
                        write_log("mods update deps\n" + traceback.format_exc())
                    if new != old:
                        (MODS_DIR / old).unlink(missing_ok=True)
                    for dct in (self.cfg["mr_mods"], self.cfg["opt_mods"]):
                        for info in dct.values():
                            if isinstance(info, dict) and info.get("file") == old:
                                info.update(file=new, id=ver.get("id"), ver=ver.get("version_number"))
                    if old in self.cfg["opt_deps"]:
                        self.cfg["opt_deps"] = [new if x == old else x for x in self.cfg["opt_deps"]]
                    done += 1
                except Exception:
                    write_log(f"mods update {old}\n" + traceback.format_exc())
                    self.upd_state[old] = "update"
            save_cfg(self.cfg)
        finally:
            self._upd_busy = False

            def fin():
                self._upd_keep = True  # итог обновления не затираем сообщением о перепроверке
                self.refresh_mods()
                self.upd_msg(f"Обновлено модов: {done}/{len(found)}")
                self.check_updates(force=True)
            self.ui(fin)

    def delete_mods(self, sel):
        if sel and messagebox.askyesno("Удалить", f"Удалить выбранные моды: {len(sel)} шт.?"):
            for name in sel:
                (MODS_DIR / name).unlink(missing_ok=True)
            self.refresh_mods()

    def open_dir(self, path):
        path.mkdir(parents=True, exist_ok=True)
        open_path(path)

    # ── статус и прогресс ──
    def ui(self, fn):
        self.after(0, fn)

    def set_status(self, text):
        self.ui(lambda: self.status.set(text))

    def _on_status(self, *args):
        if self.status_item:
            try:
                self.cv.itemconfig(self.status_item, text=self.status.get())
            except Exception:
                pass

    def set_prog(self, value=None, maximum=None):
        if value is not None:
            self.prog_value = value
        if maximum is not None:
            self.prog_max = max(maximum, 1)
        self.draw_progress()

    def draw_progress(self):
        if self.prog_fill is not None:
            frac = max(0.0, min(1.0, self.prog_value / max(self.prog_max, 1)))
            self.cv.coords(self.prog_fill, 52, 282, 52 + 488 * frac, 290)

    def set_playing(self, v):
        self.playing = v
        self._inst_cache = (0.0, [])
        if self.current == "play":
            self.show("play")

    # ── версии и запуск ──
    def load_versions(self):
        try:
            vl = [(v["id"], v["type"]) for v in mll.utils.get_version_list()]
        except Exception:
            return  # без интернета остаётся версия из конфига

        def apply():
            self.vlist = vl
            self.vtypes = dict(vl)
            self.versions = self.filter_versions()
            self.apply_loader_versions()
        self.ui(apply)

    def play(self):
        acc = dict(self.active_acc())
        s = {"acc": acc, "nick": acc["name"], "ver": self.version.get().strip(),
             "ram": max(1, int(self.ram.get())), "loader": self.loader, "jvm_args": self.jvm.get(),
             "close": self.close_on_start.get(), "mode": acc["type"], "ely_skins": self.ely_skins.get()}
        self.set_prog(value=0)
        self.set_playing(True)
        threading.Thread(target=self.run_game, args=(s,), daemon=True).start()

    def java_component(self, ver):
        """Какая Java нужна версии. У старых версий (до 1.17) в json её нет: берём Java 8."""
        vid = ver
        for _ in range(4):
            try:
                data = json.loads((GAME_DIR / "versions" / vid / f"{vid}.json").read_text(encoding="utf-8"))
            except Exception:
                return None
            comp = (data.get("javaVersion") or {}).get("component")
            if comp:
                return comp
            vid = data.get("inheritsFrom")
            if not vid:
                break
        return "jre-legacy"

    def java_major(self, ver):
        """Какая главная версия Java нужна игре (из json версии) или None, если json нет."""
        vid = ver
        for _ in range(4):
            try:
                data = json.loads((GAME_DIR / "versions" / vid / f"{vid}.json").read_text(encoding="utf-8"))
            except Exception:
                return None
            m = (data.get("javaVersion") or {}).get("majorVersion")
            if m:
                return int(m)
            vid = data.get("inheritsFrom")
            if not vid:
                break
        return 8

    def pick_java(self, ver, cb):
        """Java, выбранная на вкладке «Код игры». Ошибки показываем пользователю, а не прячем."""
        mode = self.cfg.get("java_mode", "auto")
        if mode == "auto":
            return None
        need = self.java_major(ver) or major_guess(ver)
        if mode == "custom":
            p = self.cfg.get("java_custom", "")
            if not p or not Path(p).is_file():
                raise RuntimeError("Выбранный файл Java не найден. Выбери Java заново на вкладке «Код игры».")
            return p
        if mode == "system":
            p = shutil.which("javaw") or shutil.which("java")
            if not p:
                raise RuntimeError("Java в системе не найдена. Выбери другую Java на вкладке «Код игры».")
            return p
        n = mode[len("temurin"):]
        if n:
            major = int(n)
            if major < need:
                raise RuntimeError(f"Этой версии игры нужна Java {need} или новее, а выбрана Temurin {major}. "
                                   "Выбери другую Java на вкладке «Код игры».")
        else:
            major = lts_for(need)
        return ensure_temurin(major, cb["setStatus"])

    def find_java(self, ver, cb):
        """Находит (или докачивает) Java, нужную для этой версии игры."""
        chosen = self.pick_java(ver, cb)
        if chosen:
            return chosen
        try:
            comp = self.java_component(ver)
            if comp:
                path = mll.runtime.get_executable_path(comp, str(GAME_DIR))
                if not path:
                    self.set_status("Скачиваю Java…")
                    mll.runtime.install_jvm_runtime(comp, str(GAME_DIR), callback=cb)
                    path = mll.runtime.get_executable_path(comp, str(GAME_DIR))
                if path:
                    return path
        except Exception:
            write_log("find_java\n" + traceback.format_exc())
        return shutil.which("javaw") or shutil.which("java")

    def run_game(self, s):
        try:
            ver, ram, loader, mode = s["ver"], s["ram"], s["loader"], s["mode"]
            if not ver:
                raise RuntimeError("Не выбрана версия игры.")
            if mode == "ely" and not s["acc"].get("accessToken"):
                raise RuntimeError("Сначала войди в Ely.by на вкладке «Аккаунт».")
            self.cfg.update(version=ver, loader=loader, ram=ram,
                            jvm_args=s["jvm_args"], close_on_start=s["close"], ely_skins=s["ely_skins"])
            save_cfg(self.cfg)

            GAME_DIR.mkdir(parents=True, exist_ok=True)
            cb = {
                "setStatus": self.set_status,
                "setMax": lambda m: self.ui(lambda: self.set_prog(maximum=m)),
                "setProgress": lambda v: self.ui(lambda: self.set_prog(value=v)),
            }

            if not self.vanilla_ok(ver):
                mll.install.install_minecraft_version(ver, str(GAME_DIR), callback=cb)

            # Java нужна уже для установщика Fabric, поэтому ищем её заранее
            java = self.find_java(ver, cb)
            if not java:
                raise RuntimeError("Не удалось найти или скачать Java.")
            os.environ["PATH"] = str(Path(java).parent) + os.pathsep + os.environ.get("PATH", "")

            self.switch_mods(MODS_GROUP[loader])
            version_id = ver
            if loader != "vanilla":
                version_id = self.ensure_loader(loader, ver, java, cb)

            jvm = ([f"-Xmx{ram}G", f"-Xms{min(ram, 2)}G"]
                   + JVM_PRESET_FLAGS.get(self.cfg.get("jvm_preset"), []) + s["jvm_args"].split())
            options = {
                "username": s["nick"],
                "uuid": str(uuid.uuid3(uuid.NAMESPACE_OID, "OfflinePlayer:" + s["nick"])),
                "token": "",
                "launcherName": "Ember",
                "executablePath": java,
            }

            if mode == "ely":
                self.set_status("Проверяю вход Ely.by…")
                try:
                    data = ely_request("/refresh", {"accessToken": s["acc"]["accessToken"],
                                                    "clientToken": self.client_token()})
                except Exception as e:
                    raise RuntimeError(f"Сессия Ely.by недействительна, войди заново на вкладке «Аккаунт».\n({e})")
                prof = data["selectedProfile"]
                for a in self.cfg["accounts"]:
                    if a["id"] == s["acc"]["id"]:
                        a.update(accessToken=data["accessToken"], uuid=prof["id"], name=prof["name"])
                save_cfg(self.cfg)
                agent = ensure_authlib(self.set_status)
                jvm.insert(0, f"-javaagent:{agent}={ELY_INJECTOR_API}")
                options.update(username=prof["name"], uuid=prof["id"], token=data["accessToken"])

            options["jvmArguments"] = jvm
            cmd = mll.command.get_minecraft_command(version_id, str(GAME_DIR), options)
            if s["ely_skins"]:  # скины Ely.by по нику: видны на любых серверах, в том числе офлайн
                try:
                    got = ensure_ely_authlib(ver, self.set_status)
                    if got:
                        write_log(f"патч скинов Ely.by: authlib {got[0]}, подменено путей: {swap_authlib(cmd, *got)}")
                except Exception:
                    write_log("патч скинов Ely.by\n" + traceback.format_exc())
                    self.set_status("Патч скинов Ely.by не поставился, запускаю без него")
            write_log(f"version_id={version_id}\nmode={mode}\ncmd[0]={cmd[0]}\n"
                      f"cmd[0] exists={Path(cmd[0]).is_file()}\ncwd exists={GAME_DIR.is_dir()}")
            if not Path(cmd[0]).is_file():
                raise RuntimeError(f"Не найден файл Java:\n{cmd[0]}")
            self.set_status("Игра запущена")
            self.ui(lambda: self.set_prog(value=0))
            flags = 0
            if sys.platform == "win32":
                c0 = Path(cmd[0])
                if self.cfg.get("java_console"):  # окно с логом игры: только если включено в настройках
                    if c0.name.lower() == "javaw.exe" and c0.with_name("java.exe").is_file():
                        cmd[0] = str(c0.with_name("java.exe"))
                    flags = 0x00000010  # CREATE_NEW_CONSOLE
                else:  # консоль выключена: берём javaw и просим Windows не открывать чёрное окно
                    if c0.name.lower() == "java.exe" and c0.with_name("javaw.exe").is_file():
                        cmd[0] = str(c0.with_name("javaw.exe"))
                    flags = 0x08000000  # CREATE_NO_WINDOW
            if flags:
                proc = subprocess.Popen(cmd, cwd=str(GAME_DIR), creationflags=flags)
            else:
                proc = subprocess.Popen(cmd, cwd=str(GAME_DIR))
            self.ui(lambda: self.music_game_started(proc))
            if s["close"]:
                self.ui(lambda: self.after(1500, self.destroy))
        except Exception as e:
            details = traceback.format_exc()
            write_log(details)
            msg = (f"{type(e).__name__}: {e}\n\nПодробности скопированы в буфер обмена "
                   f"и записаны в:\n{LOG_FILE}\n\n" + details[-700:])

            def show_error():
                try:
                    self.clipboard_clear()
                    self.clipboard_append(LOG_FILE.read_text(encoding="utf-8", errors="replace"))
                except Exception:
                    pass
                messagebox.showerror("Ошибка", msg)
            self.set_status("Ошибка запуска")
            self.ui(show_error)
        finally:
            self.ui(lambda: self.set_playing(False))


if __name__ == "__main__":
    App().mainloop()
