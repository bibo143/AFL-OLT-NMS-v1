# PyInstaller spec for OLT NMS backend.
# Build: pyinstaller olt-nms.spec
# Or:    pyinstaller --onefile --name olt-nms app/main.py
# (the .spec file gives finer control — used by CI)

# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

block_cipher = None

a = Analysis(
    ['app/main.py'],
    pathex=[],
    binaries=[],
    datas=[
        # Include Alembic migration files so `alembic upgrade head` works
        ('migrations/**/*', 'migrations'),
        # Include .env.example for first-run setup hints
        ('.env.example', '.'),
        # Include a README pointer for windows installer banners
        ('../README.md', 'README.md'),
        # Bundle the SPA so the exe is a single-file deploy.
        # PyInstaller normalizes paths to be relative to the .spec file location,
        # so we use src as the source and ship it as "src/" next to the binary.
        ('../src/index.html', 'src'),
        ('../src/styles.css', 'src'),
        ('../src/data.js',   'src'),
        ('../src/app.js',    'src'),
        ('../src/api.js',    'src'),
        ('../src/login.js',  'src'),
    ],
    hiddenimports=[
        # SQLAlchemy async backends (PyInstaller sometimes misses these)
        'sqlalchemy.dialects.postgresql',
        'asyncpg',
        'psycopg2',
        # pysnmp uses dynamic imports; list its key subpackages
        'pysnmp.hlapi.asyncio',
        'pysnmp.entity.engine',
        'pysnmp.entity.rfc3413',
        'pysnmp.carrier.asyncio',
        'pysnmp.proto',
        'pyasn1.type',
        # Passlib / bcrypt use ctypes-loaded native libs
        'passlib.handlers.bcrypt',
        'bcrypt',
        # APScheduler
        'apscheduler.schedulers.asyncio',
        'apscheduler.triggers.interval',
        # python-jose for JWT
        'jose',
        'cryptography',
        # alembic runtime
        'alembic',
        'alembic.runtime.migration',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # Trim modules we don't need to keep size down
        'tkinter', 'matplotlib', 'numpy', 'pandas', 'scipy',
        'pytest', 'setuptools', 'wheel', 'pip',
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    name='olt-nms',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,                # show console (logs visible). Set False for windowed app.
    disable_windowed_traceback=False,
    target_arch=None,            # x86_64 default; use 'x86_64' or 'arm64' explicitly.
    codesign_identity=None,
    entitlements_file=None,
    icon=None,                   # add 'app.ico' if you have one
)
