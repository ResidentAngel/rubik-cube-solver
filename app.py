"""Desktop Rubik's Cube 3×3 solver."""

from __future__ import annotations

import queue
import re
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from rubik_solver import Cube, init_solver, solve


FACES = "URFDLB"
COLORS = {
    "U": ("Белый", "#f5f5f2"),
    "R": ("Красный", "#e84c4c"),
    "F": ("Зелёный", "#37b779"),
    "D": ("Жёлтый", "#ffd44a"),
    "L": ("Оранжевый", "#ff963f"),
    "B": ("Синий", "#4d8bdf"),
    "-": ("Пусто", "#536075"),
}
POSITIONS = {"U": (3, 0), "L": (0, 3), "F": (3, 3),
             "R": (6, 3), "B": (9, 3), "D": (3, 6)}
SOLVED = "".join(face * 9 for face in FACES)


class CubeApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Кубик Рубика 3×3 — решатель")
        self.geometry("920x690")
        self.minsize(760, 580)
        self.configure(bg="#171d2b")

        self.stickers = list(SOLVED)
        self.selected = tk.StringVar(value="U")
        self.status = tk.StringVar(value="Выберите цвет и заполните грани кубика.")
        self.step_label = tk.StringVar(value="Решение ещё не найдено")
        self.scramble = tk.StringVar(value="R U R' U' F2 D L2 B")
        self.solution_moves: list[str] = []
        self.states: list[str] = []
        self.step = 0
        self.results: queue.Queue[tuple[str, object]] = queue.Queue()
        self.busy = False
        self._build_ui()
        self._draw_cube()
        self.after(100, self._poll_results)

    def _build_ui(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TButton", padding=(13, 8), font=("Segoe UI", 10))
        style.configure("TEntry", padding=7, font=("Consolas", 10))

        header = tk.Frame(self, bg="#171d2b")
        header.pack(fill="x", padx=24, pady=(20, 8))
        tk.Label(header, text="Кубик Рубика 3×3", font=("Segoe UI", 22, "bold"),
                 fg="#f6f7fb", bg="#171d2b").pack(anchor="w")
        tk.Label(header, text="Раскрасьте развёртку и получите решение по ходам",
                 font=("Segoe UI", 11), fg="#aab7ca", bg="#171d2b").pack(anchor="w")

        body = tk.Frame(self, bg="#171d2b")
        body.pack(fill="both", expand=True, padx=24, pady=10)
        left = tk.Frame(body, bg="#222c3d", padx=16, pady=16)
        left.pack(side="left", fill="both", expand=True)
        right = tk.Frame(body, bg="#222c3d", padx=18, pady=16, width=260)
        right.pack(side="right", fill="y", padx=(14, 0))
        right.pack_propagate(False)

        tk.Label(left, text="РАЗВЁРТКА", bg="#222c3d", fg="#c5d0df",
                 font=("Segoe UI", 10, "bold")).pack(anchor="w")
        self.canvas = tk.Canvas(left, bg="#222c3d", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True, pady=(8, 0))
        self.canvas.bind("<Configure>", lambda _event: self._draw_cube())
        self.canvas.bind("<Button-1>", self._paint_sticker)

        tk.Label(right, text="ЦВЕТ НАКЛЕЙКИ", bg="#222c3d", fg="#c5d0df",
                 font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 8))
        for face, (name, color) in COLORS.items():
            row = tk.Frame(right, bg="#222c3d")
            row.pack(fill="x", pady=2)
            tk.Radiobutton(row, text=f"{face}  {name}", variable=self.selected, value=face,
                           bg="#222c3d", fg="#edf1f7", selectcolor="#39465b",
                           activebackground="#222c3d", activeforeground="#ffffff",
                           font=("Segoe UI", 10), anchor="w").pack(side="left", fill="x", expand=True)
            tk.Label(row, bg=color, width=3).pack(side="right", padx=5)

        tk.Label(right, text="ПРИМЕР ПЕРЕМЕШИВАНИЯ", bg="#222c3d", fg="#c5d0df",
                 font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(22, 7))
        ttk.Entry(right, textvariable=self.scramble).pack(fill="x")
        ttk.Button(right, text="Применить к собранному", command=self._apply_scramble).pack(fill="x", pady=(7, 0))
        ttk.Button(right, text="Собранный кубик", command=self._reset).pack(fill="x", pady=(16, 0))
        ttk.Button(right, text="Очистить наклейки", command=self._clear).pack(fill="x", pady=(7, 0))
        self.solve_button = ttk.Button(right, text="Найти решение", command=self._start_solve)
        self.solve_button.pack(fill="x", pady=(16, 0))

        footer = tk.Frame(self, bg="#171d2b")
        footer.pack(fill="x", padx=24, pady=(0, 20))
        tk.Label(footer, textvariable=self.status, bg="#171d2b", fg="#d0d9e7",
                 font=("Segoe UI", 10), anchor="w", wraplength=850).pack(fill="x", pady=(0, 9))
        controls = tk.Frame(footer, bg="#171d2b")
        controls.pack(fill="x")
        self.prev_button = ttk.Button(controls, text="← Назад", command=lambda: self._show_step(-1))
        self.prev_button.pack(side="left")
        self.next_button = ttk.Button(controls, text="Вперёд →", command=lambda: self._show_step(1))
        self.next_button.pack(side="right")
        tk.Label(controls, textvariable=self.step_label, bg="#171d2b", fg="#f6f7fb",
                 font=("Segoe UI", 12, "bold"), anchor="center").pack(side="left", fill="x", expand=True)
        self._update_navigation()

    def _draw_cube(self) -> None:
        self.canvas.delete("all")
        width = max(self.canvas.winfo_width(), 500)
        height = max(self.canvas.winfo_height(), 380)
        tile = min((width - 30) / 12, (height - 30) / 9)
        ox = (width - 12 * tile) / 2
        oy = (height - 9 * tile) / 2
        current = self.states[self.step] if self.states else "".join(self.stickers)
        for face in FACES:
            col0, row0 = POSITIONS[face]
            self.canvas.create_text(ox + (col0 + 1.5) * tile,
                                    oy + row0 * tile - 8,
                                    text=face, fill="#b7c5d7", font=("Segoe UI", 9, "bold"))
            for index in range(9):
                col = col0 + index % 3
                row = row0 + index // 3
                x1, y1 = ox + col * tile + 2, oy + row * tile + 2
                x2, y2 = ox + (col + 1) * tile - 2, oy + (row + 1) * tile - 2
                sticker_index = FACES.index(face) * 9 + index
                fill = COLORS[current[sticker_index]][1]
                self.canvas.create_rectangle(x1, y1, x2, y2, fill=fill,
                                             outline="#0d1320", width=2,
                                             tags=(f"sticker:{sticker_index}",))
                if index == 4:
                    self.canvas.create_text((x1 + x2) / 2, (y1 + y2) / 2,
                                            text=face, fill="#192130",
                                            font=("Segoe UI", max(9, int(tile * .35)), "bold"))

    def _paint_sticker(self, event: tk.Event) -> None:
        if self.busy:
            return
        item = self.canvas.find_closest(event.x, event.y)
        if not item:
            return
        tags = self.canvas.gettags(item[0])
        tag = next((value for value in tags if value.startswith("sticker:")), None)
        if tag is None:
            return
        index = int(tag.split(":")[1])
        if index % 9 == 4:
            self.status.set("Центры граней закреплены: они задают обозначения цветов.")
            return
        self.stickers[index] = self.selected.get()
        self._discard_solution()
        self._draw_cube()
        self.status.set("Наклейка изменена. Проверьте все 54 цвета перед решением.")

    def _discard_solution(self) -> None:
        self.solution_moves.clear()
        self.states.clear()
        self.step = 0
        self._update_navigation()

    def _reset(self) -> None:
        self.stickers = list(SOLVED)
        self._discard_solution()
        self._draw_cube()
        self.status.set("Показан собранный кубик.")

    def _clear(self) -> None:
        self.stickers = [face if index % 9 == 4 else "-"
                         for face in FACES for index in range(9)]
        self._discard_solution()
        self._draw_cube()
        self.status.set("Заполните все наклейки, кроме центров.")

    def _apply_scramble(self) -> None:
        if self.busy:
            return
        self.busy = True
        self.solve_button.configure(state="disabled")
        self.status.set("Подготавливаю пример перемешивания…")
        threading.Thread(target=self._scramble_worker,
                         args=(self.scramble.get().strip(),), daemon=True).start()

    def _scramble_worker(self, algorithm: str) -> None:
        try:
            if any(not re.fullmatch(r"[URFDLB](?:2|')?", move)
                   for move in algorithm.split()):
                raise ValueError("Допустимы только ходы U, R, F, D, L, B с суффиксами ' или 2.")
            init_solver()
            cube = Cube().move(algorithm)
            self.results.put(("scramble", cube.as_string()))
        except Exception as exc:
            self.results.put(("scramble_error", str(exc)))

    def _start_solve(self) -> None:
        facelets = "".join(self.stickers)
        if "-" in facelets:
            messagebox.showerror("Не все цвета введены", "Заполните все наклейки кубика.")
            return
        if any(facelets.count(face) != 9 for face in FACES):
            messagebox.showerror("Неверное число цветов", "Каждый из шести цветов должен встречаться ровно 9 раз.")
            return
        try:
            cube = Cube.from_string(facelets)
            if cube.as_string() != facelets:
                raise ValueError("Такое сочетание наклеек не соответствует деталям кубика.")
            valid = cube.verify()
        except (ValueError, KeyError, IndexError) as exc:
            messagebox.showerror("Неверное состояние", str(exc))
            return
        if valid is not True:
            messagebox.showerror("Невозможное состояние кубика", str(valid))
            return
        if cube.is_solved():
            self._discard_solution()
            self.status.set("Кубик уже собран.")
            return
        self.busy = True
        self.solve_button.configure(state="disabled")
        self.status.set("Подготавливаю таблицы и ищу решение. Первый запуск может занять время…")
        threading.Thread(target=self._solve_worker, args=(facelets,), daemon=True).start()

    def _solve_worker(self, facelets: str) -> None:
        try:
            init_solver()
            cube = Cube.from_string(facelets)
            answer = solve(cube)
            if answer is None:
                raise RuntimeError("Решение не найдено в допустимой глубине поиска.")
            moves = answer.split()
            states = [facelets]
            for move in moves:
                cube.move(move)
                states.append(cube.as_string())
            if not cube.is_solved():
                raise RuntimeError("Проверка последовательности ходов не прошла.")
            self.results.put(("ok", (moves, states)))
        except Exception as exc:
            self.results.put(("error", str(exc)))

    def _poll_results(self) -> None:
        try:
            kind, payload = self.results.get_nowait()
        except queue.Empty:
            pass
        else:
            self.busy = False
            self.solve_button.configure(state="normal")
            if kind == "error":
                messagebox.showerror("Ошибка решения", str(payload))
                self.status.set("Не удалось построить решение. Проверьте ввод и повторите попытку.")
            elif kind == "scramble_error":
                messagebox.showerror("Неверные ходы", str(payload))
                self.status.set("Не удалось применить перемешивание.")
            elif kind == "scramble":
                self.stickers = list(payload)
                self._discard_solution()
                self._draw_cube()
                self.status.set("Перемешивание применено. Нажмите «Найти решение».")
            else:
                moves, states = payload
                self.solution_moves = moves
                self.states = states
                self.step = 0
                self._update_navigation()
                self._draw_cube()
                self.status.set(f"Решение найдено: {len(moves)} ходов. Нажимайте «Вперёд», повторяя ход на кубике.")
        self.after(100, self._poll_results)

    def _show_step(self, delta: int) -> None:
        self.step = min(max(self.step + delta, 0), len(self.solution_moves))
        self._update_navigation()
        self._draw_cube()

    def _update_navigation(self) -> None:
        self.prev_button.configure(state="normal" if self.step > 0 else "disabled")
        self.next_button.configure(state="normal" if self.step < len(self.solution_moves) else "disabled")
        if not self.states:
            self.step_label.set("Решение ещё не найдено")
        elif self.step == 0:
            self.step_label.set(f"Начальное состояние · 0 / {len(self.solution_moves)}")
        else:
            self.step_label.set(f"Ход {self.step} / {len(self.solution_moves)}: {self.solution_moves[self.step - 1]}")


if __name__ == "__main__":
    CubeApp().mainloop()
