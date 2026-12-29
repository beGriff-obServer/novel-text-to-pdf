import ctypes
import os
from pathlib import Path
import re
import sys
import tempfile
import tkinter as tk
from tkinter import messagebox, ttk
from playwright.sync_api import sync_playwright
from pdf_presets import INPUT_DIR, OUTPUT_DIR, PAPER_PRESETS
from pdf_renderer import build_cover_page_pdf, render_html_to_pdf, render_merged_pdf, render_single_pdf
from pdf_typesetter import build_html, build_pages, load_text_safely

# ダークカーキ（迷彩・ミリタリーOD色）配色パレット
KHAKI_BG = "#232B1E"        # メイン背景（深いミリタリーオリーブ）
KHAKI_PANEL = "#2E3827"     # 枠内背景（ODグリーン・カーキ）
KHAKI_BTN = "#435238"       # ボタン背景（迷彩カーキグリーン）
KHAKI_BTN_ACT = "#556847"   # ボタン押下・ホバー時
KHAKI_INPUT = "#192015"     # 入力欄・選択ボックス背景
KHAKI_FG = "#EEF2E8"        # メイン文字色（生成り白）
KHAKI_ACCENT = "#C8DBB8"    # 枠タイトル文字色（ライトオリーブ）
KHAKI_BORDER = "#566948"    # 枠線色

def apply_dark_titlebar(win):
    try:
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id())
        value = ctypes.c_int(2)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(value), ctypes.sizeof(value))
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 19, ctypes.byref(value), ctypes.sizeof(value))
    except Exception:
        pass

def show_khaki_msg(parent, title: str, message: str):
    dlg = tk.Toplevel(parent)
    dlg.title(title)
    w, h = 420, 165
    dlg.geometry(f"{w}x{h}+{(dlg.winfo_screenwidth()-w)//2}+{(dlg.winfo_screenheight()-h)//2}")
    dlg.resizable(False, False)
    dlg.configure(bg=KHAKI_BG)
    apply_dark_titlebar(dlg)

    tk.Label(
        dlg, text=message, font=("Yu Gothic UI", 9),
        bg=KHAKI_BG, fg=KHAKI_FG, justify="left", wraplength=380
    ).pack(expand=True, padx=20, pady=(16, 8))

    btn = tk.Button(
        dlg, text="OK", font=("Yu Gothic UI", 9, "bold"), width=12,
        bg=KHAKI_BTN, fg=KHAKI_FG, activebackground=KHAKI_BTN_ACT, activeforeground=KHAKI_FG,
        relief="groove", command=dlg.destroy
    )
    btn.pack(pady=(0, 14))
    btn.focus_set()
    dlg.bind("<Return>", lambda e: dlg.destroy())
    dlg.bind("<Escape>", lambda e: dlg.destroy())
    dlg.grab_set()
    parent.wait_window(dlg)

def run_config_dialog(root, default_in_dir: Path):
    from tkinter import filedialog
    result = {}
    box = tk.Toplevel(root)
    box.title("縦書き小説PDF 一括変換ツール v4.4")
    w, h = 880, 515
    box.geometry(f"{w}x{h}+{(box.winfo_screenwidth()-w)//2}+{(box.winfo_screenheight()-h)//2}")
    box.resizable(False, False)
    box.configure(bg=KHAKI_BG)
    apply_dark_titlebar(box)

    selected_dir_var = tk.StringVar(value=str(default_in_dir.resolve()))
    paper_var = tk.StringVar(value="a4")
    merge_var = tk.BooleanVar(value=True)
    cover_var = tk.BooleanVar(value=True)
    init_title = default_in_dir.name if default_in_dir.name != INPUT_DIR else "作品タイトル"
    title_var = tk.StringVar(value=init_title)
    cover_img_var = tk.StringVar(value="")
    footer_var = tk.BooleanVar(value=True)
    bouten_var = tk.StringVar(value="•")

    main_container = tk.Frame(box, bg=KHAKI_BG)
    main_container.pack(fill="both", expand=True, padx=16, pady=12)

    left_col = tk.Frame(main_container, bg=KHAKI_BG)
    left_col.pack(side="left", fill="both", expand=True, padx=(0, 8))

    right_col = tk.Frame(main_container, bg=KHAKI_BG)
    right_col.pack(side="right", fill="both", expand=True, padx=(8, 0))

    dir_frame = tk.LabelFrame(
        left_col, text=" 入力テキストフォルダ設定 ", font=("Yu Gothic UI", 9, "bold"),
        bg=KHAKI_PANEL, fg=KHAKI_ACCENT, highlightbackground=KHAKI_BORDER, padx=10, pady=6
    )
    dir_frame.pack(fill="x", pady=(0, 8))

    dir_row = tk.Frame(dir_frame, bg=KHAKI_PANEL)
    dir_row.pack(fill="x")

    dir_lbl = tk.Label(dir_row, text=f"フォルダ：{default_in_dir.name}", font=("Yu Gothic UI", 9), width=32, anchor="w", bg=KHAKI_PANEL, fg=KHAKI_FG)
    dir_lbl.pack(side="left")

    def choose_folder():
        chosen = filedialog.askdirectory(title="テキスト(.txt)が入ったフォルダを選択", initialdir=selected_dir_var.get())
        if chosen:
            p = Path(chosen)
            selected_dir_var.set(str(p))
            dir_lbl.config(text=f"フォルダ：{p.name}")
            if p.name != INPUT_DIR:
                title_var.set(p.name)

    tk.Button(
        dir_row, text="フォルダ変更...", font=("Yu Gothic UI", 9),
        bg=KHAKI_BTN, fg=KHAKI_FG, activebackground=KHAKI_BTN_ACT, activeforeground=KHAKI_FG,
        relief="groove", command=choose_folder
    ).pack(side="right")

    paper_frame = tk.LabelFrame(
        left_col, text=" 用紙サイズ・組版プリセット ", font=("Yu Gothic UI", 9, "bold"),
        bg=KHAKI_PANEL, fg=KHAKI_ACCENT, highlightbackground=KHAKI_BORDER, padx=10, pady=6
    )
    paper_frame.pack(fill="x", pady=(0, 8))

    def on_paper_change():
        footer_var.set(paper_var.get() != "iphone16e")

    for key in ("a4", "bunko", "shinsho", "iphone16e"):
        tk.Radiobutton(
            paper_frame,
            text=PAPER_PRESETS[key]["label"],
            variable=paper_var,
            value=key,
            font=("Yu Gothic UI", 9),
            bg=KHAKI_PANEL,
            fg=KHAKI_FG,
            selectcolor=KHAKI_INPUT,
            activebackground=KHAKI_PANEL,
            activeforeground=KHAKI_FG,
            command=on_paper_change,
        ).pack(anchor="w", pady=1)
    mode_frame = tk.LabelFrame(
        left_col, text=" 出力モード設定 ", font=("Yu Gothic UI", 9, "bold"),
        bg=KHAKI_PANEL, fg=KHAKI_ACCENT, highlightbackground=KHAKI_BORDER, padx=10, pady=6
    )
    mode_frame.pack(fill="both", expand=True)

    def toggle_cover_state():
        is_m = merge_var.get()
        is_c = cover_var.get()
        chk_cover.config(state="normal" if is_m else "disabled")
        ent_title.config(state="normal" if is_m else "disabled")
        btn_img.config(state="normal" if (not is_m or is_c) else "disabled")
        btn_img_clr.config(state="normal" if (not is_m or is_c) else "disabled")

    tk.Radiobutton(
        mode_frame,
        text="フォルダ内の全テキストを1冊のPDFに結合出力する（章ごとに改ページ）",
        variable=merge_var,
        value=True,
        font=("Yu Gothic UI", 9),
        bg=KHAKI_PANEL,
        fg=KHAKI_FG,
        selectcolor=KHAKI_INPUT,
        activebackground=KHAKI_PANEL,
        activeforeground=KHAKI_FG,
        command=toggle_cover_state,
    ).pack(anchor="w")

    sub_cover = tk.Frame(mode_frame, bg=KHAKI_PANEL)
    sub_cover.pack(fill="x", padx=(18, 0), pady=(2, 2))

    chk_cover = tk.Checkbutton(
        sub_cover,
        text="1ページ目に表紙を入れる（ファイル名兼用）：",
        variable=cover_var,
        font=("Yu Gothic UI", 9),
        bg=KHAKI_PANEL,
        fg=KHAKI_FG,
        selectcolor=KHAKI_INPUT,
        activebackground=KHAKI_PANEL,
        activeforeground=KHAKI_FG,
        disabledforeground="#7A8273",
        command=toggle_cover_state,
    )
    chk_cover.pack(side="left")

    ent_title = tk.Entry(
        sub_cover, textvariable=title_var, font=("Yu Gothic UI", 9), width=16,
        bg=KHAKI_INPUT, fg=KHAKI_FG, insertbackground=KHAKI_FG,
        disabledbackground="#252A21", disabledforeground="#7A8273", relief="flat"
    )
    ent_title.pack(side="left", padx=(4, 0))

    sub_img = tk.Frame(mode_frame, bg=KHAKI_PANEL)
    sub_img.pack(fill="x", padx=(18, 0), pady=(2, 4))

    img_lbl = tk.Label(
        sub_img, text="表紙画像（任意）：未選択", font=("Yu Gothic UI", 9),
        width=26, anchor="w", bg=KHAKI_PANEL, fg=KHAKI_FG
    )
    img_lbl.pack(side="left")

    def choose_cover_img():
        chosen = filedialog.askopenfilename(
            title="表紙画像を選択（PNG / JPG / WebP）",
            filetypes=[("画像ファイル", "*.png;*.jpg;*.jpeg;*.webp"), ("すべてのファイル", "*.*")],
        )
        if chosen:
            p = Path(chosen)
            cover_img_var.set(str(p))
            short_name = p.name if len(p.name) <= 14 else p.name[:12] + "…"
            img_lbl.config(text=f"表紙画像：{short_name}")
            toggle_cover_state()

    def clear_cover_img():
        cover_img_var.set("")
        img_lbl.config(text="表紙画像（任意）：未選択")
        toggle_cover_state()

    btn_img_clr = tk.Button(
        sub_img, text="解除", font=("Yu Gothic UI", 8),
        bg=KHAKI_BTN, fg=KHAKI_FG, activebackground=KHAKI_BTN_ACT, activeforeground=KHAKI_FG,
        relief="groove", command=clear_cover_img
    )
    btn_img_clr.pack(side="right", padx=(4, 0))

    btn_img = tk.Button(
        sub_img, text="画像選択...", font=("Yu Gothic UI", 8),
        bg=KHAKI_BTN, fg=KHAKI_FG, activebackground=KHAKI_BTN_ACT, activeforeground=KHAKI_FG,
        relief="groove", command=choose_cover_img
    )
    btn_img.pack(side="right")

    tk.Radiobutton(
        mode_frame,
        text="ファイルごとに個別のPDFとして出力する（従来通り）",
        variable=merge_var,
        value=False,
        font=("Yu Gothic UI", 9),
        bg=KHAKI_PANEL,
        fg=KHAKI_FG,
        selectcolor=KHAKI_INPUT,
        activebackground=KHAKI_PANEL,
        activeforeground=KHAKI_FG,
        command=toggle_cover_state,
    ).pack(anchor="w")

    tk.Checkbutton(
        mode_frame,
        text="ページ番号（‐ 1 ‐）を表示する",
        variable=footer_var,
        font=("Yu Gothic UI", 9),
        bg=KHAKI_PANEL,
        fg=KHAKI_FG,
        selectcolor=KHAKI_INPUT,
        activebackground=KHAKI_PANEL,
        activeforeground=KHAKI_FG,
    ).pack(anchor="w", pady=(6, 0))
    bouten_row = tk.Frame(mode_frame, bg=KHAKI_PANEL)
    bouten_row.pack(fill="x", pady=(6, 0))

    tk.Label(
        bouten_row, text="傍点の種類：", font=("Yu Gothic UI", 9),
        bg=KHAKI_PANEL, fg=KHAKI_FG
    ).pack(side="left")

    for b_label, b_val in [("黒丸（•）", "•"), ("ゴマ点（﹅）", "﹅")]:
        tk.Radiobutton(
            bouten_row, text=b_label, variable=bouten_var, value=b_val,
            font=("Yu Gothic UI", 9), bg=KHAKI_PANEL, fg=KHAKI_FG,
            selectcolor=KHAKI_INPUT, activebackground=KHAKI_PANEL, activeforeground=KHAKI_FG,
        ).pack(side="left", padx=(4, 8))

    style_frame = tk.LabelFrame(
        right_col, text=" スタイルを選択して変換開始 ", font=("Yu Gothic UI", 9, "bold"),
        bg=KHAKI_PANEL, fg=KHAKI_ACCENT, highlightbackground=KHAKI_BORDER, padx=12, pady=8
    )
    style_frame.pack(fill="both", expand=True)

    items = [
        ("1. 黒背景・白文字 ／ ゴシック体（高速・画面向け）", [(True, "gothic")]),
        ("2. 白背景・黒文字 ／ ゴシック体（高速・印刷向け）", [(False, "gothic")]),
        ("3. 黒背景・白文字 ／ 明朝体（小説風・描画に時間要）", [(True, "mincho")]),
        ("4. 白背景・黒文字 ／ 明朝体（文庫風・描画に時間要）", [(False, "mincho")]),
        ("5. 全4種類を一括出力（※長編は1種ずつ推奨）", [(True, "gothic"), (False, "gothic"), (True, "mincho"), (False, "mincho")]),
    ]

    def start_with(job):
        in_path = Path(selected_dir_var.get())
        txts = sorted(p for p in in_path.glob("*.txt") if not p.name.startswith("_統合版_"))
        if not txts:
            show_khaki_msg(box, "ファイルなし", f"「{in_path.name}」の中にテキストファイル(.txt)がありません。")
            return
        result["tasks"] = job
        result["paper"] = paper_var.get()
        result["in_dir"] = in_path
        result["txt_files"] = txts
        result["merge"] = merge_var.get()
        result["cover"] = cover_var.get()
        result["title"] = title_var.get()
        result["cover_img"] = cover_img_var.get()
        result["show_footer"] = footer_var.get()
        result["bouten"] = bouten_var.get()
        box.destroy()

    for idx, (text, job) in enumerate(items):
        if idx == 4:
            tk.Frame(style_frame, height=1, bg=KHAKI_BORDER).pack(fill="x", padx=8, pady=8)
        tk.Button(
            style_frame,
            text=text,
            font=("Yu Gothic UI", 9),
            width=44,
            height=2,
            bg=KHAKI_BTN,
            fg=KHAKI_FG,
            activebackground=KHAKI_BTN_ACT,
            activeforeground=KHAKI_FG,
            relief="groove",
            command=lambda j=job: start_with(j),
        ).pack(pady=4, fill="x")

    def run_preview():
        in_path = Path(selected_dir_var.get())
        txts = sorted(p for p in in_path.glob("*.txt") if not p.name.startswith("_統合版_"))
        if not txts:
            show_khaki_msg(box, "ファイルなし", f"「{in_path.name}」の中にテキストファイル(.txt)がありません。")
            return
        try:
            box.config(cursor="watch")
            box.update()
            layout = PAPER_PRESETS[paper_var.get()]
            raw_sample = load_text_safely(txts[0])[:2500]
            pages_html, _ = build_pages(
                raw_sample, layout, start_page_num=1,
                show_footer=footer_var.get(), bouten_char=bouten_var.get()
            )
            prev_dir = Path(tempfile.gettempdir()) / "novel_pdf_preview"
            prev_dir.mkdir(parents=True, exist_ok=True)
            out_prev = prev_dir / "preview_check.pdf"
            with sync_playwright() as pw:
                br = pw.chromium.launch()
                try:
                    from pypdf import PdfReader, PdfWriter
                    writer = PdfWriter()
                    if merge_var.get() and cover_var.get():
                        c_pdf = build_cover_page_pdf(
                            br, prev_dir, layout, True, "gothic",
                            title_var.get(), cover_img_var.get()
                        )
                        if c_pdf:
                            for p in PdfReader(str(c_pdf)).pages:
                                writer.add_page(p)
                    t_html = prev_dir / "preview_body.html"
                    t_pdf = prev_dir / "preview_body.pdf"
                    render_html_to_pdf(
                        br, build_html(pages_html, layout, True, "gothic"),
                        t_pdf, t_html, layout
                    )
                    for p in PdfReader(str(t_pdf)).pages[:2]:
                        writer.add_page(p)
                    with open(out_prev, "wb") as f:
                        writer.write(f)
                finally:
                    br.close()
            os.startfile(str(out_prev))
        except PermissionError:
            show_khaki_msg(box, "ファイル使用中", "プレビュー用PDFが開かれたままです。\n一度PDFを閉じてから再度お試しください。")
        except Exception as err:
            show_khaki_msg(box, "プレビューエラー", f"プレビュー生成中にエラーが発生しました:\n{err}")
        finally:
            box.config(cursor="")

    tk.Frame(style_frame, height=1, bg=KHAKI_BORDER).pack(fill="x", padx=8, pady=(8, 6))
    tk.Button(
        style_frame,
        text="🔍 プレビュー確認（表紙＋本文先頭2ページを即座に表示）",
        font=("Yu Gothic UI", 9, "bold"),
        width=44,
        height=2,
        bg="#35472B",
        fg=KHAKI_ACCENT,
        activebackground=KHAKI_BTN_ACT,
        activeforeground=KHAKI_FG,
        relief="groove",
        command=run_preview,
    ).pack(pady=(2, 2), fill="x")
    box.grab_set()
    root.wait_window(box)
    return result

def launch_gui_app():
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    root = tk.Tk()
    root.withdraw()

    default_in = Path(INPUT_DIR)
    default_in.mkdir(parents=True, exist_ok=True)

    cfg = run_config_dialog(root, default_in)
    if not cfg:
        return

    tasks = cfg["tasks"]
    layout = PAPER_PRESETS[cfg["paper"]]
    txt_files = cfg["txt_files"]
    is_merge = cfg["merge"]
    use_cover = cfg["cover"]
    book_title = cfg["title"]
    cover_img = cfg["cover_img"]
    show_footer = cfg["show_footer"]
    bouten_char = cfg["bouten"]

    prog_win = tk.Toplevel(root)
    prog_win.title("PDF変換中...")
    pw_w, pw_h = 420, 150
    prog_win.geometry(f"{pw_w}x{pw_h}+{(prog_win.winfo_screenwidth()-pw_w)//2}+{(prog_win.winfo_screenheight()-pw_h)//2}")
    prog_win.resizable(False, False)
    prog_win.configure(bg=KHAKI_BG)
    apply_dark_titlebar(prog_win)

    status_var = tk.StringVar(value="ブラウザエンジンを起動しています...")
    tk.Label(prog_win, textvariable=status_var, font=("Yu Gothic UI", 9), bg=KHAKI_BG, fg=KHAKI_FG).pack(pady=(16, 8))

    style = ttk.Style()
    style.theme_use("default")
    style.configure("Khaki.Horizontal.TProgressbar", troughcolor=KHAKI_INPUT, background="#6D8259", bordercolor=KHAKI_BORDER)

    pbar = ttk.Progressbar(prog_win, length=360, mode="determinate", style="Khaki.Horizontal.TProgressbar")
    pbar.pack(pady=(0, 12))

    cancel_flag = {"cancelled": False}
    def on_cancel():
        cancel_flag["cancelled"] = True
        status_var.set("キャンセル処理中...（現在の章が終わり次第停止します）")
        btn_cancel.config(state="disabled")

    btn_cancel = tk.Button(
        prog_win, text="キャンセル", font=("Yu Gothic UI", 9), width=14,
        bg=KHAKI_BTN, fg=KHAKI_FG, activebackground=KHAKI_BTN_ACT, activeforeground=KHAKI_FG,
        relief="groove", command=on_cancel
    )
    btn_cancel.pack()
    prog_win.protocol("WM_DELETE_WINDOW", on_cancel)
    prog_win.update()

    def update_progress(curr, total, fname, style_idx=1, style_total=1):
        pbar["maximum"] = total
        pbar["value"] = curr
        prefix = f"[スタイル {style_idx}/{style_total}] " if style_total > 1 else ""
        status_var.set(f"{prefix}処理中 ({curr}/{total}) : {fname}")
        prog_win.update()

    out_p = Path(OUTPUT_DIR)
    out_p.mkdir(parents=True, exist_ok=True)

    try:
        completed = True
        with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
            for s_idx, (dark, font) in enumerate(tasks, 1):
                if cancel_flag["cancelled"]:
                    completed = False
                    break
                label = f"{layout['suffix']}_{'黒背景' if dark else '白背景'}_{'游明朝' if font == 'mincho' else 'HGゴシックE'}"
                br = pw.chromium.launch()
                try:
                    if is_merge:
                        safe_title = re.sub(r'[\\/:*?"<>|]', "_", book_title.strip()) or "結合作品"
                        out_file = out_p / f"{safe_title}{label}.pdf"
                        ok = render_merged_pdf(
                            br,
                            txt_files,
                            out_file,
                            tmp,
                            layout,
                            dark,
                            font,
                            use_cover,
                            book_title,
                            show_footer,
                            lambda c, t, fn, si=s_idx, st=len(tasks): update_progress(c, t, fn, si, st),
                            cancel_flag,
                            cover_img,
                            bouten_char,
                        )
                        if not ok:
                            completed = False
                            break
                    else:
                        total = len(txt_files)
                        for idx, item in enumerate(txt_files, 1):
                            if cancel_flag["cancelled"]:
                                completed = False
                                break
                            update_progress(idx, total, item.name, s_idx, len(tasks))
                            raw_text = load_text_safely(item)
                            parsed = build_pages(raw_text, layout, show_footer=show_footer, bouten_char=bouten_char)
                            if cancel_flag["cancelled"]:
                                completed = False
                                break
                            render_single_pdf(br, item, raw_text, parsed, out_p / f"{item.stem}{label}.pdf", tmp, layout, dark, font, show_footer, cover_img)
                finally:
                    br.close()

        prog_win.destroy()

        if not completed:
            show_khaki_msg(root, "中断", "変換をキャンセルしました。")
        else:
            done_msg = "全4種類の変換が完了しました。" if len(tasks) == 4 else "PDFの変換が完了しました。"
            show_khaki_msg(root, "完了", done_msg)
            if os.path.isdir(OUTPUT_DIR):
                os.startfile(OUTPUT_DIR)

    except PermissionError:
        prog_win.destroy()
        show_khaki_msg(root, "ファイル使用中", "出力先のPDFが他のソフトで開かれています。\nPDFを閉じてからもう一度実行してください。")
    except Exception as err:
        prog_win.destroy()
        show_khaki_msg(root, "エラー", f"変換エラーが発生しました:\n{err}")

if __name__ == "__main__":
    launch_gui_app()