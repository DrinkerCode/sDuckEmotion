@echo off
chcp 65001 >nul
echo ==============================================
echo           小鸭AI版环境安装脚本
echo ==============================================
echo 检测Python环境...
python --version > nul 2>&1
if errorlevel 1 (
    echo 错误：未找到Python！请先安装Python并添加到系统环境变量
    pause
    exit /b 1
)

echo 检测pip是否可用...
pip --version > nul 2>&1
if errorlevel 1 (
    echo 尝试使用python -m pip...
    set PIP_CMD=python -m pip
) else (
    set PIP_CMD=pip
)

echo 开始安装依赖库...
echo 1/3 安装基础依赖...
%PIP_CMD% install --upgrade pip
%PIP_CMD% install requests pyqt6 pillow openai

echo 2/3 安装音频相关依赖...
:: 先安装pipwin，再用pipwin装pyaudio（避免编译失败）
%PIP_CMD% install pipwin
python -m pipwin install pyaudio
%PIP_CMD% install pygame websocket-client speechrecognition

echo 3/3 安装系统监控和OCR依赖...
%PIP_CMD% install psutil pytesseract

:: 提示用户安装Tesseract OCR引擎
echo 请手动下载并安装Tesseract OCR引擎：
echo 下载地址：https://github.com/UB-Mannheim/tesseract/wiki
echo 安装时请选择中文语言包，并将安装目录添加到系统环境变量PATH中

echo.
echo ==============================================
echo 环境配置完成！
pause