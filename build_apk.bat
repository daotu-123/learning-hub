@echo off
chcp 65001 >nul
rem ============================================================
rem  Workbench APK one-click build (overwrite 工作台.apk)
rem  Requires: JDK17 + Android SDK already set up in build-tools
rem ============================================================
cd /d <项目根>\app
set "JAVA_HOME=<项目根>\build-tools\jdk-17.0.2"
set "ANDROID_HOME=<项目根>\build-tools\android-sdk"
echo Building release APK...
call <项目根>\build-tools\gradle-8.7\bin\gradle.bat assembleRelease --no-daemon
if errorlevel 1 (
    echo.
    echo BUILD FAILED - see messages above.
    pause
    exit /b 1
)
copy /y "app\build\outputs\apk\release\app-release.apk" "<项目根>\apk\工作台.apk" >nul
echo.
echo Done! APK: <项目根>\apk\工作台.apk
echo Send it to your phone and install (overwrites old version).
pause
