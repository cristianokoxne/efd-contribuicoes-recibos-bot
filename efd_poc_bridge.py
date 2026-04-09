from __future__ import annotations

import ctypes
import json
import subprocess
import sys
import time
import tkinter as tk
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import win32clipboard
from pyjab.jabdriver import JABDriver


EFD_EXE = Path(r"C:\Arquivos de Programas RFB\Programas SPED\EFD-Contribuicoes\SpedContribuicoes.exe")
EFD_DIR = EFD_EXE.parent
JAB_SWITCH = EFD_DIR / "jre" / "bin" / "jabswitch.exe"
JAB_DLL = EFD_DIR / "jre" / "bin" / "windowsaccessbridge-64.dll"
WORKSPACE_DIR = Path(__file__).resolve().parent / "EFDPisCofins"
MAIN_WINDOW_TOKEN = "EFD Contribui"
OUTPUT_PREFIX = "recibos gerados"
VISUALIZER_TITLE_TOKEN = "Visualizar recibo de transmiss"
SAVE_DIALOG_TOKEN = "Salvar"
REPORT_TITLE_TOKEN = "Recibo"
FILE_DIALOG_TOKEN = "Arquivo"
TAB_DELAY = 0.35
ACTION_DELAY = 0.2
POST_OPEN_DELAY = 0.35
POST_EXIBIR_DELAY = 0.35
BETWEEN_COMPANIES_DELAY = 0.3

USER32 = ctypes.WinDLL("user32", use_last_error=True)

MONTH_OPTIONS = [
    ("01", "Janeiro"),
    ("02", "Fevereiro"),
    ("03", "Marco"),
    ("04", "Abril"),
    ("05", "Maio"),
    ("06", "Junho"),
    ("07", "Julho"),
    ("08", "Agosto"),
    ("09", "Setembro"),
    ("10", "Outubro"),
    ("11", "Novembro"),
    ("12", "Dezembro"),
]


@dataclass
class WindowInfo:
    hwnd: int
    title: str
    class_name: str
    pid: int


@dataclass
class UserSelection:
    month: str
    year: str

    @property
    def competence(self) -> str:
        return f"{self.month}{self.year}"


@dataclass
class CompanyFiles:
    company_name: str
    txt_path: Path | None
    rec_path: Path | None

    @property
    def ready(self) -> bool:
        return self.txt_path is not None and self.rec_path is not None


@dataclass
class AutomationResult:
    company_name: str
    success: bool
    detail: str


def log(message: str) -> None:
    print(message, flush=True)


def run(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, check=True, text=True, capture_output=True)


def app_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def config_path() -> Path:
    return app_base_dir() / "config.json"


def load_config() -> dict[str, str]:
    path = config_path()
    if not path.exists():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    if not isinstance(raw, dict):
        return {}
    result: dict[str, str] = {}
    for key in ("efd_exe", "source_dir", "output_dir"):
        value = raw.get(key)
        if isinstance(value, str) and value.strip():
            result[key] = value.strip()
    return result


def save_config(efd_exe: Path, source_dir: Path, output_dir: Path) -> None:
    payload = {
        "efd_exe": str(efd_exe),
        "source_dir": str(source_dir),
        "output_dir": str(output_dir),
    }
    config_path().write_text(json.dumps(payload, indent=2), encoding="utf-8")


def set_efd_paths(exe_path: Path) -> None:
    global EFD_EXE, EFD_DIR, JAB_SWITCH, JAB_DLL
    EFD_EXE = exe_path
    EFD_DIR = exe_path.parent
    JAB_SWITCH = EFD_DIR / "jre" / "bin" / "jabswitch.exe"
    JAB_DLL = EFD_DIR / "jre" / "bin" / "windowsaccessbridge-64.dll"


def enable_access_bridge() -> None:
    if not JAB_SWITCH.exists():
        raise FileNotFoundError(f"jabswitch nao encontrado em {JAB_SWITCH}")
    log("Ativando Java Access Bridge...")
    result = run([str(JAB_SWITCH), "/enable"])
    if result.stdout.strip():
        log(result.stdout.strip())


def kill_existing_efd() -> None:
    log("Fechando instancias atuais do EFD...")
    subprocess.run(["taskkill", "/IM", "SpedContribuicoes.exe", "/F"], check=False, capture_output=True, text=True)
    subprocess.run(["taskkill", "/IM", "javaw.exe", "/F"], check=False, capture_output=True, text=True)
    time.sleep(2)


def start_efd() -> None:
    if not EFD_EXE.exists():
        raise FileNotFoundError(f"Executavel do EFD nao encontrado em {EFD_EXE}")
    log("Abrindo EFD Contribuicoes...")
    subprocess.Popen([str(EFD_EXE)], cwd=str(EFD_DIR))


def enum_windows() -> list[WindowInfo]:
    windows: list[WindowInfo] = []
    enum_proc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    USER32.IsWindowVisible.argtypes = [ctypes.c_void_p]
    USER32.GetWindowTextW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
    USER32.GetClassNameW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
    USER32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]

    @enum_proc
    def callback(hwnd: int, _lparam: int) -> bool:
        if not USER32.IsWindowVisible(hwnd):
            return True
        title_buffer = ctypes.create_unicode_buffer(512)
        class_buffer = ctypes.create_unicode_buffer(256)
        pid = ctypes.c_ulong()
        USER32.GetWindowTextW(hwnd, title_buffer, 512)
        USER32.GetClassNameW(hwnd, class_buffer, 256)
        USER32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        title = title_buffer.value.strip()
        if title:
            windows.append(
                WindowInfo(
                    hwnd=int(hwnd),
                    title=title,
                    class_name=class_buffer.value,
                    pid=pid.value,
                )
            )
        return True

    USER32.EnumWindows(callback, 0)
    return windows


def wait_for_window(predicate, timeout: float) -> WindowInfo:
    deadline = time.time() + timeout
    while time.time() < deadline:
        for window in enum_windows():
            if predicate(window):
                return window
        time.sleep(0.5)
    raise TimeoutError("Janela esperada nao apareceu dentro do timeout.")


def connect_driver(hwnd: int, timeout: int = 20) -> JABDriver:
    return JABDriver(hwnd=hwnd, timeout=timeout, bridge_dll=str(JAB_DLL))


def set_foreground(hwnd: int) -> None:
    USER32.SetForegroundWindow(hwnd)
    time.sleep(ACTION_DELAY)


def press_key(vk_code: int) -> None:
    KEYEVENTF_KEYUP = 0x0002
    USER32.keybd_event(vk_code, 0, 0, 0)
    USER32.keybd_event(vk_code, 0, KEYEVENTF_KEYUP, 0)
    time.sleep(TAB_DELAY)


def press_hotkey(*vk_codes: int) -> None:
    KEYEVENTF_KEYUP = 0x0002
    for code in vk_codes:
        USER32.keybd_event(code, 0, 0, 0)
    for code in reversed(vk_codes):
        USER32.keybd_event(code, 0, KEYEVENTF_KEYUP, 0)
    time.sleep(ACTION_DELAY)


def press_alt_key(char: str) -> None:
    if len(char) != 1:
        raise ValueError("press_alt_key aceita somente um caractere.")
    press_hotkey(0x12, ord(char.upper()))


def set_clipboard_text(text: str) -> None:
    win32clipboard.OpenClipboard()
    try:
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardText(text, win32clipboard.CF_UNICODETEXT)
    finally:
        win32clipboard.CloseClipboard()


def paste_text(text: str) -> None:
    set_clipboard_text(text)
    press_hotkey(0x11, 0x56)


def press_tab(count: int = 1) -> None:
    for _ in range(count):
        press_key(0x09)


def press_enter() -> None:
    press_key(0x0D)


def press_escape() -> None:
    press_key(0x1B)


def press_ctrl_r() -> None:
    press_hotkey(0x11, 0x52)


def press_ctrl_s() -> None:
    press_hotkey(0x11, 0x53)


def click_screen_point(x: int, y: int) -> None:
    MOUSEEVENTF_LEFTDOWN = 0x0002
    MOUSEEVENTF_LEFTUP = 0x0004
    USER32.SetCursorPos(x, y)
    time.sleep(0.1)
    USER32.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
    USER32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
    time.sleep(ACTION_DELAY)


def window_rect(hwnd: int) -> tuple[int, int, int, int]:
    class RECT(ctypes.Structure):
        _fields_ = [
            ("left", ctypes.c_long),
            ("top", ctypes.c_long),
            ("right", ctypes.c_long),
            ("bottom", ctypes.c_long),
        ]

    rect = RECT()
    USER32.GetWindowRect(hwnd, ctypes.byref(rect))
    return rect.left, rect.top, rect.right, rect.bottom


def collect_years(root_dir: Path) -> list[str]:
    if not root_dir.exists():
        return [str(date.today().year)]
    years: set[str] = set()
    for item in root_dir.rglob("*"):
        if item.is_dir() and item.name.isdigit() and len(item.name) == 4:
            years.add(item.name)
        elif item.is_file():
            stem = item.stem.upper()
            if len(stem) >= 6 and stem[:2].isdigit() and stem[2:6].isdigit():
                years.add(stem[2:6])
    years.add(str(date.today().year))
    return sorted(years, reverse=True)


def prompt_user_selection(root_dir: Path) -> tuple[UserSelection, Path, Path, Path]:
    cfg = load_config()
    default_efd = cfg.get("efd_exe", str(EFD_EXE))
    default_source = cfg.get("source_dir", str(root_dir))
    default_output = cfg.get("output_dir", str(app_base_dir()))

    source_for_years = Path(default_source)
    if not source_for_years.exists() or not source_for_years.is_dir():
        source_for_years = root_dir
    years = collect_years(source_for_years)
    default_year = years[0] if years else str(date.today().year)
    default_month = time.strftime("%m")

    root = tk.Tk()
    root.title("Gerar Recibos de Transmissao")
    root.resizable(False, False)
    root.attributes("-topmost", True)

    month_var = tk.StringVar()
    year_var = tk.StringVar(value=default_year)
    folder_var = tk.StringVar(value=default_source)
    efd_var = tk.StringVar(value=default_efd)
    output_var = tk.StringVar(value=default_output)
    result: dict[str, str] = {}

    frame = ttk.Frame(root, padding=16)
    frame.grid(row=0, column=0, sticky="nsew")

    ttk.Label(frame, text="Selecione EFD, pasta fonte, pasta destino, mes e ano.").grid(
        row=0, column=0, columnspan=2, sticky="w", pady=(0, 12)
    )

    ttk.Label(frame, text="Executavel do EFD").grid(row=1, column=0, columnspan=2, sticky="w", pady=(0, 6))
    efd_entry = ttk.Entry(frame, textvariable=efd_var, width=46)
    efd_entry.grid(row=2, column=0, sticky="we", padx=(0, 8))

    def browse_efd() -> None:
        selected = filedialog.askopenfilename(
            title="Selecione o SpedContribuicoes.exe",
            initialdir=str(Path(efd_var.get()).parent) if efd_var.get().strip() else str(Path.home()),
            filetypes=[("Executavel EFD", "SpedContribuicoes.exe"), ("Executavel", "*.exe"), ("Todos", "*.*")],
            parent=root,
        )
        if selected:
            efd_var.set(selected)

    ttk.Button(frame, text="Selecionar...", command=browse_efd).grid(row=2, column=1, sticky="we")

    ttk.Label(frame, text="Pasta das empresas").grid(row=3, column=0, columnspan=2, sticky="w", pady=(10, 6))
    folder_entry = ttk.Entry(frame, textvariable=folder_var, width=46)
    folder_entry.grid(row=4, column=0, sticky="we", padx=(0, 8))

    def browse_folder() -> None:
        selected = filedialog.askdirectory(
            title="Selecione a pasta raiz das empresas",
            initialdir=folder_var.get() or str(Path.home()),
            parent=root,
        )
        if selected:
            folder_var.set(selected)

    ttk.Button(frame, text="Selecionar...", command=browse_folder).grid(row=4, column=1, sticky="we")

    ttk.Label(frame, text="Pasta destino dos recibos").grid(row=5, column=0, columnspan=2, sticky="w", pady=(10, 6))
    output_entry = ttk.Entry(frame, textvariable=output_var, width=46)
    output_entry.grid(row=6, column=0, sticky="we", padx=(0, 8))

    def browse_output() -> None:
        selected = filedialog.askdirectory(
            title="Selecione a pasta destino dos recibos",
            initialdir=output_var.get() or str(Path.home()),
            parent=root,
        )
        if selected:
            output_var.set(selected)

    ttk.Button(frame, text="Selecionar...", command=browse_output).grid(row=6, column=1, sticky="we")

    ttk.Label(frame, text="Mes").grid(row=7, column=0, sticky="w", pady=(10, 6))
    month_combo = ttk.Combobox(
        frame,
        state="readonly",
        textvariable=month_var,
        values=[f"{code} - {label}" for code, label in MONTH_OPTIONS],
        width=20,
    )
    month_combo.grid(row=8, column=0, sticky="we", padx=(0, 12))
    month_combo.set(next(f"{code} - {label}" for code, label in MONTH_OPTIONS if code == default_month))

    ttk.Label(frame, text="Ano").grid(row=7, column=1, sticky="w", pady=(10, 6))
    year_combo = ttk.Combobox(frame, state="readonly", textvariable=year_var, values=years, width=12)
    year_combo.grid(row=8, column=1, sticky="we")

    def submit() -> None:
        month_text = month_combo.get().strip()
        year_text = year_combo.get().strip()
        folder_text = folder_var.get().strip()
        efd_text = efd_var.get().strip()
        output_text = output_var.get().strip()
        if not efd_text:
            messagebox.showerror("Dados invalidos", "Selecione o executavel do EFD.")
            return
        efd_exe = Path(efd_text)
        if not efd_exe.exists() or not efd_exe.is_file():
            messagebox.showerror("Dados invalidos", "Executavel do EFD nao encontrado.")
            return
        if efd_exe.suffix.lower() != ".exe":
            messagebox.showerror("Dados invalidos", "Selecione um arquivo .exe valido do EFD.")
            return
        jab_switch = efd_exe.parent / "jre" / "bin" / "jabswitch.exe"
        jab_dll = efd_exe.parent / "jre" / "bin" / "windowsaccessbridge-64.dll"
        if not jab_switch.exists() or not jab_dll.exists():
            messagebox.showerror(
                "Dados invalidos",
                "Estrutura do EFD invalida. Verifique se selecionou o SpedContribuicoes.exe correto.",
            )
            return
        if not folder_text:
            messagebox.showerror("Dados invalidos", "Selecione a pasta das empresas.")
            return
        selected_root = Path(folder_text)
        if not selected_root.exists() or not selected_root.is_dir():
            messagebox.showerror("Dados invalidos", "A pasta selecionada nao existe.")
            return
        if not month_text or not year_text:
            messagebox.showerror("Dados invalidos", "Selecione o mes e o ano.")
            return
        if not output_text:
            messagebox.showerror("Dados invalidos", "Selecione a pasta destino dos recibos.")
            return
        selected_output = Path(output_text)
        if not selected_output.exists() or not selected_output.is_dir():
            messagebox.showerror("Dados invalidos", "A pasta destino nao existe.")
            return
        result["month"] = month_text.split(" - ", 1)[0]
        result["year"] = year_text
        result["folder"] = str(selected_root)
        result["efd_exe"] = str(efd_exe)
        result["output_dir"] = str(selected_output)
        try:
            save_config(efd_exe=efd_exe, source_dir=selected_root, output_dir=selected_output)
        except Exception as exc:
            messagebox.showwarning("Aviso", f"Nao foi possivel salvar configuracao: {exc}")
        root.destroy()

    def cancel() -> None:
        root.destroy()

    button_frame = ttk.Frame(frame)
    button_frame.grid(row=9, column=0, columnspan=2, sticky="e", pady=(16, 0))
    ttk.Button(button_frame, text="Cancelar", command=cancel).grid(row=0, column=0, padx=(0, 8))
    ttk.Button(button_frame, text="Continuar", command=submit).grid(row=0, column=1)

    root.bind("<Return>", lambda _event: submit())
    root.bind("<Escape>", lambda _event: cancel())
    efd_entry.focus_set()
    root.mainloop()

    if (
        "month" not in result
        or "year" not in result
        or "folder" not in result
        or "efd_exe" not in result
        or "output_dir" not in result
    ):
        raise SystemExit("Operacao cancelada pelo usuario.")
    return (
        UserSelection(month=result["month"], year=result["year"]),
        Path(result["folder"]),
        Path(result["efd_exe"]),
        Path(result["output_dir"]),
    )


def company_directories(root_dir: Path) -> list[Path]:
    return sorted([item for item in root_dir.iterdir() if item.is_dir()])


def find_candidate_files(company_dir: Path, competence: str) -> CompanyFiles:
    txt_candidates = sorted(
        path for path in company_dir.rglob("*")
        if path.is_file() and path.name.upper() == f"{competence}.TXT"
    )
    rec_candidates = sorted(
        path for path in company_dir.rglob("*")
        if path.is_file() and path.name.upper() == f"{competence}.REC"
    )
    return CompanyFiles(
        company_name=company_dir.name,
        txt_path=txt_candidates[0] if txt_candidates else None,
        rec_path=rec_candidates[0] if rec_candidates else None,
    )


def build_processing_list(root_dir: Path, competence: str) -> list[CompanyFiles]:
    companies = [find_candidate_files(company_dir, competence) for company_dir in company_directories(root_dir)]
    ready = sum(1 for company in companies if company.ready)
    missing = len(companies) - ready
    log(f"Empresas encontradas: {len(companies)}")
    log(f"Empresas prontas para processar: {ready}")
    log(f"Empresas com arquivo faltante: {missing}")
    return companies


def prepare_output_paths(selection: UserSelection, output_base_dir: Path) -> tuple[Path, Path]:
    folder_name = f"{OUTPUT_PREFIX} - {date.today().isoformat()} - {selection.competence}"
    output_dir = output_base_dir / folder_name
    output_dir.mkdir(exist_ok=True)
    history_path = output_dir.with_suffix(".txt")
    return output_dir, history_path


def append_history(history_path: Path, line: str) -> None:
    with history_path.open("a", encoding="utf-8") as handle:
        handle.write(line + "\n")


def initialize_history(history_path: Path, selection: UserSelection) -> None:
    header = [
        f"Competencia: {selection.competence}",
        f"Data de execucao: {date.today().isoformat()}",
        "",
    ]
    history_path.write_text("\n".join(header), encoding="utf-8")


def summarize_driver(driver: JABDriver) -> None:
    menus = driver.find_elements_by_role("menu")
    tabs = driver.find_elements_by_role("page tab")
    log(f"Janela Java conectada ao PID {driver.pid}")
    log(f"Menus detectados: {', '.join(menu.name for menu in menus)}")
    log(f"Abas detectadas: {', '.join(tab.name for tab in tabs)}")


def sanitized_filename(name: str) -> str:
    invalid = '<>:"/\\|?*'
    result = "".join("_" if char in invalid else char for char in name)
    return result.strip().rstrip(".")


def output_file_for_company(output_dir: Path, company: CompanyFiles, selection: UserSelection) -> Path:
    return output_dir / f"{sanitized_filename(company.company_name)} - {selection.competence}.pdf"


def dialog_hwnds_with_token(title_token: str) -> set[int]:
    return {
        window.hwnd
        for window in enum_windows()
        if window.class_name == "SunAwtDialog" and title_token in window.title
    }


def open_visualizer(main_window: WindowInfo) -> WindowInfo:
    set_foreground(main_window.hwnd)
    press_ctrl_r()
    try:
        return wait_for_window(
            lambda window: (
                window.class_name == "SunAwtDialog"
                and VISUALIZER_TITLE_TOKEN in window.title
            ),
            timeout=5,
        )
    except TimeoutError:
        # Fallback: open through menu path when Ctrl+R is ignored by focus state.
        driver = connect_driver(main_window.hwnd, timeout=10)
        efd_menu = next(menu for menu in driver.find_elements_by_role("menu") if "EFD Contribui" in menu.name)
        efd_menu.click()
        time.sleep(0.25)
        menu_items = driver.find_elements_by_role("menu item")
        visualizar = next(item for item in menu_items if "Visualizar Recibo de Transmiss" in item.name)
        visualizar.click()
        return wait_for_window(
            lambda window: (
                window.class_name == "SunAwtDialog"
                and VISUALIZER_TITLE_TOKEN in window.title
            ),
            timeout=12,
        )


def open_file_dialog_from_visualizer(dialog_window: WindowInfo, second_field: bool) -> WindowInfo:
    set_foreground(dialog_window.hwnd)
    time.sleep(POST_OPEN_DELAY)
    left, top, right, bottom = window_rect(dialog_window.hwnd)
    width = right - left
    height = bottom - top
    # Two explicit "Localizar..." buttons: first for TXT row, second for REC row.
    target_x = left + int(width * 0.83)
    target_y = top + int(height * (0.53 if not second_field else 0.69))
    click_screen_point(target_x, target_y)
    return wait_for_window(
        lambda window: (
            window.class_name == "SunAwtDialog"
            and FILE_DIALOG_TOKEN in window.title
        ),
        timeout=20,
    )


def choose_file_in_dialog(file_dialog: WindowInfo, file_path: Path) -> None:
    set_foreground(file_dialog.hwnd)
    time.sleep(POST_OPEN_DELAY)
    press_alt_key("N")
    paste_text(str(file_path))
    press_enter()
    time.sleep(POST_OPEN_DELAY)


def click_exibir(dialog_window: WindowInfo) -> None:
    set_foreground(dialog_window.hwnd)
    left, top, right, bottom = window_rect(dialog_window.hwnd)
    width = right - left
    height = bottom - top
    # "Exibir" is the left button on the bottom action row.
    exibir_x = left + int(width * 0.37)
    exibir_y = top + int(height * 0.89)
    click_screen_point(exibir_x, exibir_y)


def click_gravar(save_window: WindowInfo) -> None:
    set_foreground(save_window.hwnd)
    left, top, right, bottom = window_rect(save_window.hwnd)
    width = right - left
    height = bottom - top
    gravar_x = left + int(width * 0.865)
    gravar_y = top + int(height * 0.88)
    click_screen_point(gravar_x, gravar_y)


def fill_visualizer_dialog(dialog_window: WindowInfo, txt_path: Path, rec_path: Path) -> None:
    txt_dialog = open_file_dialog_from_visualizer(dialog_window, second_field=False)
    choose_file_in_dialog(txt_dialog, txt_path)
    rec_dialog = open_file_dialog_from_visualizer(dialog_window, second_field=True)
    choose_file_in_dialog(rec_dialog, rec_path)
    click_exibir(dialog_window)


def wait_report_window(main_window: WindowInfo, timeout: float = 25) -> WindowInfo:
    return wait_for_window(
        lambda window: (
            window.class_name in {"SunAwtFrame", "SunAwtDialog"}
            and REPORT_TITLE_TOKEN in window.title
            and window.hwnd != main_window.hwnd
        ),
        timeout=timeout,
    )


def get_foreground_hwnd() -> int:
    return int(USER32.GetForegroundWindow())


def find_report_window(main_window: WindowInfo, timeout: float = 8) -> WindowInfo:
    deadline = time.time() + timeout
    while time.time() < deadline:
        windows = enum_windows()
        foreground = get_foreground_hwnd()
        for window in windows:
            if (
                window.hwnd == foreground
                and window.hwnd != main_window.hwnd
                and REPORT_TITLE_TOKEN in window.title
            ):
                return window
        for window in windows:
            if (
                window.hwnd != main_window.hwnd
                and REPORT_TITLE_TOKEN in window.title
                and window.class_name in {"SunAwtFrame", "SunAwtDialog"}
            ):
                return window
        time.sleep(0.2)
    raise TimeoutError("janela de recibo nao detectada apos Exibir")


def open_save_dialog_from_report(report_window: WindowInfo) -> WindowInfo:
    set_foreground(report_window.hwnd)
    press_ctrl_s()
    try:
        return wait_for_window(
            lambda window: (
                window.class_name in {"#32770", "SunAwtDialog"}
                and "Salvar" in window.title
            ),
            timeout=4,
        )
    except TimeoutError:
        # Fallback: click the save icon on report toolbar when Ctrl+S is ignored.
        # Save is the left-most icon; print is to its right.
        left, top, right, bottom = window_rect(report_window.hwnd)
        width = right - left
        height = bottom - top
        save_icon_y = top + int(height * 0.22)
        for ratio_x in (0.03, 0.045):
            click_screen_point(left + int(width * ratio_x), save_icon_y)
            try:
                return wait_for_window(
                    lambda window: (
                        window.class_name in {"#32770", "SunAwtDialog"}
                        and "Salvar" in window.title
                    ),
                    timeout=3,
                )
            except TimeoutError:
                continue
        raise TimeoutError("nao abriu a janela Salvar a partir da barra de ferramentas")


def save_visualizer_output(output_path: Path, save_window: WindowInfo) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    set_foreground(save_window.hwnd)
    time.sleep(0.15)
    press_alt_key("N")
    paste_text(str(output_path))
    click_gravar(save_window)
    time.sleep(0.2)
    if not output_path.exists():
        press_hotkey(0x11, 0x53)
        time.sleep(0.2)
    if not output_path.exists():
        raise RuntimeError(f"Arquivo nao foi salvo: {output_path}")


def close_visualizer(dialog_window: WindowInfo) -> None:
    set_foreground(dialog_window.hwnd)
    press_escape()
    time.sleep(ACTION_DELAY)


def dismiss_possible_dialogs() -> None:
    for _ in range(3):
        dialogs = [
            window for window in enum_windows()
            if window.class_name == "SunAwtDialog"
            and (
                "Visualizar recibo" in window.title
                or "Aviso" in window.title
                or FILE_DIALOG_TOKEN in window.title
                or SAVE_DIALOG_TOKEN in window.title
            )
        ]
        if not dialogs:
            return
        for dialog in dialogs:
            set_foreground(dialog.hwnd)
            press_escape()
        time.sleep(ACTION_DELAY)


def process_company_receipt(
    main_window: WindowInfo,
    company: CompanyFiles,
    output_dir: Path,
    selection: UserSelection,
) -> AutomationResult:
    try:
        dismiss_possible_dialogs()
        try:
            dialog_window = open_visualizer(main_window)
        except Exception as exc:
            raise RuntimeError(f"falha ao abrir visualizador: {exc}") from exc
        try:
            fill_visualizer_dialog(dialog_window, company.txt_path, company.rec_path)
        except Exception as exc:
            raise RuntimeError(f"falha ao anexar arquivos TXT/REC: {exc}") from exc
        time.sleep(POST_EXIBIR_DELAY)
        try:
            report_window = find_report_window(main_window, timeout=10)
        except Exception as exc:
            raise RuntimeError(f"falha ao abrir relatorio apos Exibir: {exc}") from exc
        output_path = output_file_for_company(output_dir, company, selection)
        try:
            save_window = open_save_dialog_from_report(report_window)
            save_visualizer_output(output_path, save_window)
        except Exception as exc:
            raise RuntimeError(f"falha ao salvar PDF: {exc}") from exc
        set_foreground(report_window.hwnd)
        press_escape()
        close_visualizer(dialog_window)
        return AutomationResult(company.company_name, True, "status OK")
    except Exception as exc:
        dismiss_possible_dialogs()
        return AutomationResult(company.company_name, False, f"falha ao gerar recibo: {exc}")


def main() -> int:
    selection, selected_workspace, selected_efd_exe, selected_output_dir = prompt_user_selection(WORKSPACE_DIR)
    set_efd_paths(selected_efd_exe)
    enable_access_bridge()
    log(f"Competencia selecionada: {selection.competence}")
    log(f"Pasta selecionada: {selected_workspace}")
    log(f"EFD selecionado: {selected_efd_exe}")
    log(f"Pasta destino selecionada: {selected_output_dir}")

    companies = build_processing_list(selected_workspace, selection.competence)
    output_dir, history_path = prepare_output_paths(selection, selected_output_dir)
    initialize_history(history_path, selection)
    log(f"Pasta de saida: {output_dir}")
    log(f"Historico: {history_path}")

    for company in companies:
        if company.txt_path is None:
            append_history(history_path, f"{company.company_name} escrituracao do mes solicitado faltante")
        elif company.rec_path is None:
            append_history(history_path, f"{company.company_name} arquivo de recibo faltante")

    kill_existing_efd()
    start_efd()
    main_window = wait_for_window(
        lambda window: window.class_name == "SunAwtFrame" and MAIN_WINDOW_TOKEN in window.title,
        timeout=40,
    )
    log(f"Janela principal encontrada: hwnd={main_window.hwnd}, class={main_window.class_name}")

    driver = connect_driver(main_window.hwnd)
    summarize_driver(driver)

    ready_count = sum(1 for company in companies if company.ready)
    log(f"Base pronta para automacao do recibo: {ready_count} empresa(s).")

    for company in companies:
        if not company.ready:
            continue
        log(f"Processando {company.company_name}...")
        result = process_company_receipt(main_window, company, output_dir, selection)
        append_history(history_path, f"{result.company_name} {result.detail}")
        log(f"{result.company_name}: {result.detail}")
        time.sleep(BETWEEN_COMPANIES_DELAY)

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        log(f"ERRO: {exc}")
        raise
