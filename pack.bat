@echo off
chcp 65001 >nul

echo 检查Python环境...
python --version
if %errorlevel% neq 0 (
    echo Python未安装或未添加到PATH！
    pause
    exit /b 1
)

echo 检查PyInstaller...
pip list | findstr /i pyinstaller >nul
if %errorlevel% neq 0 (
    echo 安装PyInstaller...
    pip install pyinstaller -i https://pypi.tuna.tsinghua.edu.cn/simple
    if %errorlevel% neq 0 (
        echo 安装PyInstaller失败！
        pause
        exit /b 1
    )
)

echo 检查核心文件...
if not exist "oc.py" (
    echo 核心文件oc.py未找到！
    pause
    exit /b 1
)

echo 检查资源文件...
if not exist "duck.png" echo 警告：缺少duck.png
if not exist "egg.png" echo 警告：缺少egg.png
if not exist "notify.mp3" echo 警告：缺少notify.mp3

echo 开始打包...
if not exist "dist" mkdir "dist"

pyinstaller --onefile --windowed --name "XiaoYaDesktopPet" ^
--add-data="duck.png;." ^
--add-data="egg.png;." ^
--add-data="notify.mp3;." ^
--add-data="tesseract;tesseract" ^
--noupx ^
--hidden-import=requests ^
--hidden-import=psutil ^
--hidden-import=openai ^
--hidden-import=pygame ^
--hidden-import=pyaudio ^
--hidden-import=websocket-client ^
--hidden-import=speech_recognition ^
--hidden-import=pyqt6 ^
--hidden-import=PIL ^
--hidden-import=pytesseract ^
--hidden-import=packaging ^
--hidden-import=hmac ^
--hidden-import=hashlib ^
--hidden-import=wave ^
--hidden-import=threading ^
--hidden-import=json ^
"oc.py"

if %errorlevel% neq 0 (
    echo 打包失败！
    pause
    exit /b 1
)

echo 清理临时文件...
if exist "build" rmdir /s /q "build"
if exist "XiaoYaDesktopPet.spec" del /f /q "XiaoYaDesktopPet.spec"

echo 打包成功！
echo 可执行文件：%cd%\dist\XiaoYaDesktopPet.exe
echo 请将duck.png、egg.png、notify.mp3放在exe同一目录

pause