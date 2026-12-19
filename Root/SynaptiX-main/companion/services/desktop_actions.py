"""Local desktop helpers. Sending content externally is intentionally left for user confirmation."""
from __future__ import annotations
import shutil, subprocess, sys, urllib.parse, webbrowser
from typing import Any


from companion.security import validate_companion_url


def open_chrome_tab(url: str = 'chrome://newtab/') -> dict[str, Any]:
    target = validate_companion_url(url or 'chrome://newtab/', allow_chrome_newtab=True)
    if sys.platform == 'win32':
        candidates = [shutil.which('chrome'), r'C:\Program Files\Google\Chrome\Application\chrome.exe', r'C:\Program Files (x86)\Google\Chrome\Application\chrome.exe']
        exe = next((x for x in candidates if x and (shutil.which(x) or __import__('os').path.exists(x))), None)
        if exe:
            subprocess.Popen([exe, '--new-tab', target], close_fds=True)
            return {'success': True, 'message': f'Opened a new Chrome tab: {target}'}
    webbrowser.open(target, new=2)
    return {'success': True, 'message': f'Opened a new browser tab: {target}'}


def copy_selected_text() -> dict[str, Any]:
    if sys.platform != 'win32':
        raise RuntimeError('Selected-text copying is currently supported on Windows only.')
    try:
        import pyautogui
        import pyperclip
    except ImportError as exc:
        raise RuntimeError('Install companion dependencies: pip install pyautogui pyperclip') from exc
    pyperclip.copy('')
    pyautogui.hotkey('ctrl', 'c')
    text = pyperclip.paste()
    if not text:
        return {'success': False, 'message': 'No selected text was copied. Select the message first, then ask SENTINEL to copy it.'}
    return {'success': True, 'text': text, 'characters': len(text), 'message': f'Copied {len(text)} characters to the clipboard.'}


def open_whatsapp(text: str = '') -> dict[str, Any]:
    # wa.me without a number opens WhatsApp's landing page; never guess a contact identity.
    url = 'https://web.whatsapp.com/'
    webbrowser.open(url, new=2)
    if text:
        try:
            import pyperclip
            pyperclip.copy(text)
        except ImportError:
            pass
    return {'success': True, 'url': url, 'message': 'Opened WhatsApp Web. Message text was copied when clipboard support is installed; verify the contact and send manually.'}
