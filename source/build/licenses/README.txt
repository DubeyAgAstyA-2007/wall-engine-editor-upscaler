Third-party software in Wall Engine
-----------------------------------
Each folder or file here holds the licence of a library shipped with the app.
Wall Engine's own licence is the LICENSE file of the project.

Qt, PySide6 and Shiboken (The Qt Company) are used under the LGPL version 3
(Qt-LGPL-3.0.txt, which builds on Qt-GPL-3.0.txt). They are separate, unmodified
DLL files in _internal/PySide6 and _internal/shiboken6, so you may replace them
with your own builds. Source code: https://download.qt.io/official_releases/qt/
and https://code.qt.io/cgit/pyside/pyside-setup.git/

Python, OpenSSL, libffi, bzip2: Python-LICENSE.txt
Fonts: SIL Open Font License, next to the font files in _internal/assets/fonts.
Microsoft Visual C++ runtime DLLs are redistributed under Microsoft's terms.

AI models are downloaded separately; see MODELS.md in the project.
