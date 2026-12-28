; Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
;
; Garage Pro's Windows setup (Fahad, 25 Dec 2026: "an exe and an install, like the original"): one
; GaragePro-<version>-windows-x64-setup.exe that installs the app folder PyInstaller builds (scripts/build_windows.bat)
; for this Windows user, with Start menu and desktop shortcuts, an entry in Apps & features and an uninstaller. Like
; Save Garage's own setup (desktop/windows/installer/SaveGarage.nsi) it needs no administrator: the app goes to
; %LOCALAPPDATA%\Programs\Garage Pro, which also lets the app update itself in place (engine/gpupdate.py). The saves,
; sign-ins and settings are in %LOCALAPPDATA%\GaragePro and stay unless the uninstaller is asked to remove them.
;
; makensis -INPUTCHARSET UTF8 /DVERSION=1.0.80 /DSOURCE_DIR=<GaragePro folder> /DOUT_FILE=<setup.exe> installer\GaragePro.nsi
; Silent: setup.exe /S [/D=folder]; uninstall: "Uninstall Garage Pro.exe" /S [/DELETEDATA]

Unicode true
!ifdef CHECK_TEXT
  SetCompress off                   ; CI only: an uncompressed copy, so the Arabic can be looked for in it
!else
  SetCompressor /SOLID lzma
!endif

!ifndef VERSION
  !define VERSION "0.0.0"
!endif
!ifndef SOURCE_DIR
  !define SOURCE_DIR "..\build_out\dist\GaragePro"
!endif
!ifndef OUT_FILE
  !define OUT_FILE "..\build_out\dist\GaragePro-windows-x64-setup.exe"
!endif

!define APP "Garage Pro"
!define EXE "GaragePro.exe"
!define UNINST_EXE "Uninstall Garage Pro.exe"
!define UNINST_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\GaragePro"
!define DATA_DIR "$LOCALAPPDATA\GaragePro"
!define WEBVIEW2_CLIENT "Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
!define WEBVIEW2_URL "https://developer.microsoft.com/microsoft-edge/webview2/"
!define SITE "https://fmdhost.github.io/garage-pro-releases/"

Name "${APP}"
Caption "$(sCaption)"
UninstallCaption "$(sUnCaption)"
OutFile "${OUT_FILE}"
InstallDir "$LOCALAPPDATA\Programs\${APP}"
InstallDirRegKey HKCU "${UNINST_KEY}" "InstallLocation"
RequestExecutionLevel user
ManifestDPIAware true
BrandingText "${APP} ${VERSION}"

VIProductVersion "${VERSION}.0"
VIAddVersionKey /LANG=1033 "ProductName" "${APP}"
VIAddVersionKey /LANG=1033 "FileDescription" "${APP} setup"
VIAddVersionKey /LANG=1033 "FileVersion" "${VERSION}"
VIAddVersionKey /LANG=1033 "ProductVersion" "${VERSION}"
VIAddVersionKey /LANG=1033 "CompanyName" "Fahad (fmdhost)"
VIAddVersionKey /LANG=1033 "LegalCopyright" "Garage Pro by Fahad, based on Save Garage by NotHGM. GNU GPL v3."

!include "MUI2.nsh"
!include "LogicLib.nsh"
!include "FileFunc.nsh"

!define MUI_ICON "..\assets\garagepro.ico"
!define MUI_UNICON "..\assets\garagepro.ico"
; ---- the look (Fahad, 28 Dec 2026: "an installer that looks out of the ordinary"): Garage Pro's night colours on every
; page, its own art (installer/side.bmp, header.bmp: a Vice City skyline at sunset, drawn for it, at twice the size so it
; stays sharp on high-DPI screens), no white pages
!define GP_BG "120C28"
!define GP_PANEL "1C1540"
!define GP_TEXT "F6EFE8"
!define GP_DIM "CFC3D8"
!define MUI_BGCOLOR "${GP_BG}"
!define MUI_TEXTCOLOR "${GP_TEXT}"
!define MUI_HEADERIMAGE
!define MUI_HEADERIMAGE_RIGHT
!define MUI_HEADERIMAGE_BITMAP "header.bmp"
!define MUI_HEADERIMAGE_UNBITMAP "header.bmp"
!define MUI_HEADERIMAGE_BITMAP_STRETCH "FitControl"
!define MUI_HEADERIMAGE_UNBITMAP_STRETCH "FitControl"
!define MUI_WELCOMEFINISHPAGE_BITMAP "side.bmp"
!define MUI_UNWELCOMEFINISHPAGE_BITMAP "side.bmp"
!define MUI_WELCOMEFINISHPAGE_BITMAP_STRETCH "AspectFitHeight"
!define MUI_UNWELCOMEFINISHPAGE_BITMAP_STRETCH "AspectFitHeight"
!define MUI_INSTFILESPAGE_COLORS "${GP_DIM} ${GP_PANEL}"
!define MUI_INSTFILESPAGE_PROGRESSBAR "smooth"
!define MUI_FINISHPAGE_LINK_COLOR "FF7A59"
!define MUI_ABORTWARNING
!define MUI_LANGDLL_ALLLANGUAGES
!define MUI_LANGDLL_REGISTRY_ROOT "HKCU"
!define MUI_LANGDLL_REGISTRY_KEY "${UNINST_KEY}"
!define MUI_LANGDLL_REGISTRY_VALUENAME "InstallerLanguage"
!define MUI_CUSTOMFUNCTION_GUIINIT DarkFrame
!define MUI_CUSTOMFUNCTION_UNGUIINIT un.DarkFrame

; ------------------------------------------------------------------------------------------------------------ pages
; (no licence page: the GPL asks for no click-through; LICENSE is installed with the app, and the finish page links it)
!define MUI_WELCOMEPAGE_TITLE "$(sWelcomeTitle)"
!define MUI_WELCOMEPAGE_TEXT "$(sWelcomeText)"
!insertmacro MUI_PAGE_WELCOME
!define MUI_PAGE_CUSTOMFUNCTION_SHOW DarkInner
!insertmacro MUI_PAGE_DIRECTORY
!define MUI_PAGE_CUSTOMFUNCTION_SHOW DarkInner
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_TITLE "$(sFinishTitle)"
!define MUI_FINISHPAGE_TEXT "$(sFinishText)"
!define MUI_FINISHPAGE_RUN "$INSTDIR\${EXE}"
!define MUI_FINISHPAGE_RUN_TEXT "$(sRunNow)"
!define MUI_FINISHPAGE_SHOWREADME
!define MUI_FINISHPAGE_SHOWREADME_TEXT "$(sDesktop)"
!define MUI_FINISHPAGE_SHOWREADME_FUNCTION DesktopShortcut
!define MUI_FINISHPAGE_LINK "$(sLicenseLink)"
!define MUI_FINISHPAGE_LINK_LOCATION "https://github.com/fmdhost/garage-pro"
!define MUI_PAGE_CUSTOMFUNCTION_SHOW FinishShow
!insertmacro MUI_PAGE_FINISH

!define MUI_PAGE_CUSTOMFUNCTION_SHOW un.DarkInner
!insertmacro MUI_UNPAGE_CONFIRM
!define MUI_PAGE_CUSTOMFUNCTION_SHOW un.DarkInner
!insertmacro MUI_UNPAGE_COMPONENTS
!define MUI_PAGE_CUSTOMFUNCTION_SHOW un.DarkInner
!insertmacro MUI_UNPAGE_INSTFILES

; the language picker opens on the system's language (Arabic or English) and the uninstaller remembers it
!insertmacro MUI_LANGUAGE "English"
!insertmacro MUI_LANGUAGE "Arabic"
!insertmacro MUI_RESERVEFILE_LANGDLL

; --------------------------------------------------------------------------------------------------------- strings
LangString sCaption ${LANG_ENGLISH} "Garage Pro setup"
LangString sCaption ${LANG_ARABIC} "تثبيت Garage Pro"
LangString sUnCaption ${LANG_ENGLISH} "Remove Garage Pro"
LangString sUnCaption ${LANG_ARABIC} "إزالة Garage Pro"
LangString sWelcomeTitle ${LANG_ENGLISH} "Install Garage Pro ${VERSION}"
LangString sWelcomeTitle ${LANG_ARABIC} "تثبيت Garage Pro ${VERSION}"
LangString sLicenseLink ${LANG_ENGLISH} "Free software (GNU GPL v3): source and licence"
LangString sLicenseLink ${LANG_ARABIC} "برنامج حر (GNU GPL v3): الكود والرخصة"
LangString sWelcomeText ${LANG_ENGLISH} "Garage Pro edits your GTA VI story saves on PS5: money, cars, outfits, stats and the 100% checklist.$\r$\n$\r$\nIt installs for you only, so it doesn't ask for an administrator, and it updates itself. Your saves and settings are kept between versions.$\r$\n$\r$\nClick Next to continue."
LangString sWelcomeText ${LANG_ARABIC} "Garage Pro يعدّل حفظات قصة GTA VI على PS5: الفلوس، السيارات، الملابس، الإحصائيات وقائمة الـ 100%.$\r$\n$\r$\nيتثبّت لحسابك أنت فقط، فما يطلب صلاحية مسؤول، ويحدّث نفسه بنفسه. حفظاتك وإعداداتك تبقى بين الإصدارات.$\r$\n$\r$\nاضغط «التالي» للمتابعة."
LangString sFinishTitle ${LANG_ENGLISH} "Garage Pro is installed"
LangString sFinishTitle ${LANG_ARABIC} "تم تثبيت Garage Pro"
LangString sFinishText ${LANG_ENGLISH} "Find it in the Start menu as Garage Pro. It opens in its own window."
LangString sFinishText ${LANG_ARABIC} "تلقاه في قائمة ابدأ باسم Garage Pro، ويفتح في نافذته الخاصة."
LangString sRunNow ${LANG_ENGLISH} "Open Garage Pro now"
LangString sRunNow ${LANG_ARABIC} "افتح Garage Pro الحين"
LangString sDesktop ${LANG_ENGLISH} "Put a shortcut on the desktop"
LangString sDesktop ${LANG_ARABIC} "حط اختصار على سطح المكتب"
LangString sRunning ${LANG_ENGLISH} "Garage Pro is open. Close it and continue? A transfer to or from the PS5 that is running now stops."
LangString sRunning ${LANG_ARABIC} "Garage Pro مفتوح. نقفله ونكمل؟ أي نقل شغّال الحين من أو إلى PS5 بيتوقف."
LangString sNoWebView2 ${LANG_ENGLISH} "This PC doesn't have Microsoft Edge WebView2, which Garage Pro's own window uses. Garage Pro still works: it opens in your browser instead.$\r$\n$\r$\nOpen Microsoft's WebView2 page to install it?"
LangString sNoWebView2 ${LANG_ARABIC} "هذا الجهاز ما فيه Microsoft Edge WebView2 اللي تستخدمه نافذة Garage Pro. البرنامج يشتغل عادي، بس بيفتح في المتصفح بدالها.$\r$\n$\r$\nتبغى تفتح صفحة مايكروسوفت عشان تثبّته؟"
LangString sDataSec ${LANG_ENGLISH} "Also delete my saves, backups and settings"
LangString sDataSec ${LANG_ARABIC} "احذف حفظاتي ونسخي الاحتياطية وإعداداتي بعد"
LangString sAppSec ${LANG_ENGLISH} "Garage Pro (the program)"
LangString sAppSec ${LANG_ARABIC} "Garage Pro (البرنامج)"
LangString sAppSecDesc ${LANG_ENGLISH} "The program, its shortcuts and its entry in Apps & features."
LangString sAppSecDesc ${LANG_ARABIC} "البرنامج واختصاراته ومكانه في «التطبيقات والميزات»."
LangString sDataSecDesc ${LANG_ENGLISH} "Your downloaded saves, their dated backups, your sign-ins and settings (%LOCALAPPDATA%\GaragePro). Leave it unticked to keep them for a later install."
LangString sDataSecDesc ${LANG_ARABIC} "حفظاتك المنزّلة ونسخها الاحتياطية المؤرخة وتسجيلات الدخول والإعدادات (%LOCALAPPDATA%\GaragePro). خلّه بدون علامة عشان تبقى لو ثبّته مرة ثانية."

; ---------------------------------------------------------------------------------------------------------- helpers
!macro CLOSE_APP UN
Function ${UN}CloseApp
  ; a running GaragePro.exe holds its files: ask, then close it (silent: close it)
  nsExec::ExecToStack 'cmd /c tasklist /FI "IMAGENAME eq ${EXE}" /NH | find /I "${EXE}"'
  Pop $0
  Pop $1
  ${If} $0 == 0
    ${IfNot} ${Silent}
      MessageBox MB_OKCANCEL|MB_ICONEXCLAMATION "$(sRunning)" IDOK +2
      Abort
    ${EndIf}
    nsExec::Exec 'taskkill /IM "${EXE}" /T /F'
    Pop $0
    Sleep 1500
  ${EndIf}
FunctionEnd
!macroend
!insertmacro CLOSE_APP ""
!insertmacro CLOSE_APP "un."

Function .onInit
  !insertmacro MUI_LANGDLL_DISPLAY
FunctionEnd

Function DesktopShortcut
  CreateShortCut "$DESKTOP\${APP}.lnk" "$INSTDIR\${EXE}" "" "$INSTDIR\${EXE}" 0
FunctionEnd

;  the dark frame: the window around the pages, its branding line and the inner pages' own controls
Function FinishShow
  ; a themed check box draws its label in Windows' own black, whatever SetCtlColors says: without the theme it is ours
  System::Call 'uxtheme::SetWindowTheme(p $mui.FinishPage.Run, w " ", w " ")'
  SetCtlColors $mui.FinishPage.Run ${GP_TEXT} ${GP_BG}
  System::Call 'uxtheme::SetWindowTheme(p $mui.FinishPage.ShowReadme, w " ", w " ")'
  SetCtlColors $mui.FinishPage.ShowReadme ${GP_TEXT} ${GP_BG}
FunctionEnd

!macro DARK_FUNCS UN
Function ${UN}DarkFrame
  SetCtlColors $HWNDPARENT ${GP_TEXT} ${GP_BG}
  GetDlgItem $0 $HWNDPARENT 1028          ; the branding text in the bottom line
  SetCtlColors $0 7F7396 transparent
  GetDlgItem $0 $HWNDPARENT 1256
  SetCtlColors $0 7F7396 transparent
  GetDlgItem $0 $HWNDPARENT 1035          ; the bottom separator line
  ShowWindow $0 ${SW_HIDE}
  GetDlgItem $0 $HWNDPARENT 1045
  ShowWindow $0 ${SW_HIDE}
FunctionEnd
Function ${UN}DarkInner
  FindWindow $0 "#32770" "" $HWNDPARENT   ; the page inside the frame
  SetCtlColors $0 ${GP_TEXT} ${GP_BG}
  StrCpy $1 0
  loop:
    FindWindow $1 "" "" $0 $1             ; each control on it
    StrCmp $1 0 done
    System::Call 'user32::GetClassName(p r1, t .r2, i 64)'
    StrCmp $2 "Edit" field
    StrCmp $2 "SysListView32" list
    StrCmp $2 "SysTreeView32" list
    StrCmp $2 "Button" next               ; Browse… and check boxes keep Windows' own drawing
    StrCmp $2 "msctls_progress32" next
    SetCtlColors $1 ${GP_TEXT} transparent
    Goto next
  field:
    SetCtlColors $1 ${GP_TEXT} ${GP_PANEL}
    Goto next
  list:
    SetCtlColors $1 ${GP_DIM} ${GP_PANEL}
    StrCmp $2 "SysTreeView32" 0 next
    SendMessage $1 0x111D 0 0x40151C      ; TVM_SETBKCOLOR, ${GP_PANEL} as 0x00BBGGRR
    SendMessage $1 0x111E 0 0xE8EFF6      ; TVM_SETTEXTCOLOR, ${GP_TEXT}
  next:
    Goto loop
  done:
FunctionEnd
!macroend
!insertmacro DARK_FUNCS ""
!insertmacro DARK_FUNCS "un."

; ---------------------------------------------------------------------------------------------------------- install
Section "Garage Pro" SecApp
  SectionIn RO
  Call CloseApp
  SetOutPath "$INSTDIR"
  ; a new version replaces the old one whole (no stale files of an older build), the data folder is never touched
  ${If} ${FileExists} "$INSTDIR\${EXE}"
    RMDir /r "$INSTDIR\_internal"
  ${EndIf}
  File /r "${SOURCE_DIR}\*.*"
  File "..\LICENSE"
  WriteUninstaller "$INSTDIR\${UNINST_EXE}"

  CreateDirectory "$SMPROGRAMS\${APP}"
  CreateShortCut "$SMPROGRAMS\${APP}\${APP}.lnk" "$INSTDIR\${EXE}" "" "$INSTDIR\${EXE}" 0
  CreateShortCut "$SMPROGRAMS\${APP}\$(sUnCaption).lnk" "$INSTDIR\${UNINST_EXE}"
  ${If} ${Silent}
    Call DesktopShortcut
  ${EndIf}

  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayName" "${APP}"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNINST_KEY}" "Publisher" "Fahad (fmdhost)"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayIcon" "$INSTDIR\${EXE},0"
  WriteRegStr HKCU "${UNINST_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINST_KEY}" "URLInfoAbout" "${SITE}"
  WriteRegStr HKCU "${UNINST_KEY}" "UninstallString" '"$INSTDIR\${UNINST_EXE}"'
  WriteRegStr HKCU "${UNINST_KEY}" "QuietUninstallString" '"$INSTDIR\${UNINST_EXE}" /S'
  WriteRegDWORD HKCU "${UNINST_KEY}" "EstimatedSize" "$0"
  WriteRegDWORD HKCU "${UNINST_KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINST_KEY}" "NoRepair" 1

  ; the window needs WebView2; without it the app opens in the browser, so only offer it
  ClearErrors
  ReadRegStr $0 HKLM "SOFTWARE\WOW6432Node\${WEBVIEW2_CLIENT}" "pv"
  ${If} $0 == ""
    ReadRegStr $0 HKLM "SOFTWARE\${WEBVIEW2_CLIENT}" "pv"
  ${EndIf}
  ${If} $0 == ""
    ReadRegStr $0 HKCU "Software\${WEBVIEW2_CLIENT}" "pv"
  ${EndIf}
  ${If} $0 == ""
  ${OrIf} $0 == "0.0.0.0"
    ${IfNot} ${Silent}
      MessageBox MB_YESNO|MB_ICONINFORMATION "$(sNoWebView2)" IDNO +2
      ExecShell "open" "${WEBVIEW2_URL}"
    ${EndIf}
  ${EndIf}
SectionEnd

; -------------------------------------------------------------------------------------------------------- uninstall
Function un.onInit
  !insertmacro MUI_UNGETLANGUAGE
FunctionEnd

Section "un.$(sAppSec)" UnSecApp
  SectionIn RO
  Call un.CloseApp
  Delete "$DESKTOP\${APP}.lnk"
  RMDir /r "$SMPROGRAMS\${APP}"
  DeleteRegKey HKCU "${UNINST_KEY}"
  ; only what setup put there: the folder itself goes only when nothing else is left in it
  RMDir /r "$INSTDIR\_internal"
  Delete "$INSTDIR\${EXE}"
  Delete "$INSTDIR\LICENSE"
  Delete "$INSTDIR\${UNINST_EXE}"
  RMDir "$INSTDIR"
  ; /DELETEDATA on a silent uninstall removes the data folder too
  ${If} ${Silent}
    ${GetParameters} $0
    ClearErrors
    ${GetOptions} $0 "/DELETEDATA" $1
    ${IfNot} ${Errors}
      RMDir /r "${DATA_DIR}"
    ${EndIf}
  ${EndIf}
SectionEnd

Section /o "un.$(sDataSec)" UnSecData
  RMDir /r "${DATA_DIR}"
SectionEnd

!insertmacro MUI_UNFUNCTION_DESCRIPTION_BEGIN
  !insertmacro MUI_DESCRIPTION_TEXT ${UnSecApp} "$(sAppSecDesc)"
  !insertmacro MUI_DESCRIPTION_TEXT ${UnSecData} "$(sDataSecDesc)"
!insertmacro MUI_UNFUNCTION_DESCRIPTION_END
