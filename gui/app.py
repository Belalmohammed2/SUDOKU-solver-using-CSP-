import tkinter as tk
from tkinter import ttk, messagebox, filedialog

from core.board import (
    grid_size,
    box_size,
    create_empty_grid,
    check_move_constraints,
    build_unit_bitmasks,
)
from core.csp_model import initialize_domains, domains_to_readable_lists
from core.backtracking import solve_sudoku_csp, validate_user_puzzle
from core.generator import generate_random_puzzle


# Sample puzzle from Assignment 2 Part B (Page 1) for instant demo loading
assignment_sample_puzzle = [
    [7, 9, 0, 0, 1, 3, 6, 0, 0],
    [4, 0, 0, 0, 7, 0, 3, 0, 0],
    [1, 0, 0, 2, 4, 0, 9, 7, 5],
    [5, 0, 0, 6, 0, 0, 2, 0, 7],
    [0, 7, 0, 0, 0, 1, 8, 0, 0],
    [8, 0, 6, 9, 2, 0, 5, 0, 0],
    [6, 0, 1, 0, 0, 2, 0, 5, 3],
    [3, 0, 0, 0, 0, 0, 4, 0, 9],
    [0, 2, 4, 0, 3, 5, 0, 0, 0],
]


class SudokuCspGui:
    def __init__(self, root_window):
        self.root_window = root_window
        self.root_window.title("Sudoku CSP Solver — AC-3 & Backtracking")
        self.root_window.configure(bg="#181c26")
        self.root_window.resizable(False, False)

        # Board state tracking
        self.current_grid = create_empty_grid()
        self.given_clues_mask = [[False] * grid_size for _ in range(grid_size)]
        self.selected_cell = None
        self.animation_job = None
        self.is_animating = False

        # Hierarchical log/tree tracking maps
        self.arc_to_tree_node_id = {}
        self.active_guess_stack = []
        self.initial_ac3_root_id = ""
        self.node_id_to_step_data = {}

        # UI control variables
        self.active_mode = tk.StringVar(value="Mode 1: AI Auto-Solve")
        self.selected_difficulty = tk.StringVar(value="Easy")
        self.animation_speed_ms = tk.IntVar(value=35)
        self.status_message = tk.StringVar(
            value="Ready. Generate a puzzle or select a mode to begin."
        )
        self.stats_summary = tk.StringVar(
            value="Nodes: 0 | Backtracks: 0 | Arcs Checked: 0 | Pruned: 0 | Time: 0.00 ms"
        )
        self.selected_step_details = tk.StringVar(
            value="Click any step in the AC-3 log on the right to inspect newly added arcs."
        )

        # Canvas cell item references
        self.cell_rectangles = {}
        self.cell_texts = {}
        self.cell_domain_hints = {}

        self._configure_treeview_style()
        self._build_layout()
        self.load_board_into_gui(assignment_sample_puzzle, lock_given_clues=True)

    def _configure_treeview_style(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(
            "AcTree.Treeview",
            background="#141822",
            foreground="#e2e8f0",
            fieldbackground="#141822",
            rowheight=24,
            font=("Consolas", 9),
        )
        style.configure(
            "AcTree.Treeview.Heading",
            background="#252d3d",
            foreground="#f5c82d",
            font=("Segoe UI", 9, "bold"),
        )
        style.map("AcTree.Treeview", background=[("selected", "#2b4c7e")])

    def _build_layout(self):
        main_frame = tk.Frame(self.root_window, bg="#181c26", padx=16, pady=14)
        main_frame.pack(fill=tk.BOTH, expand=True)

        # --- Top Control Bar ---
        top_bar = tk.Frame(main_frame, bg="#202532", padx=12, pady=10)
        top_bar.pack(fill=tk.X, pady=(0, 12))

        tk.Label(
            top_bar, text="Mode:", fg="#f5f5f5", bg="#202532", font=("Segoe UI", 10, "bold")
        ).pack(side=tk.LEFT, padx=(0, 6))

        mode_selector = ttk.Combobox(
            top_bar,
            textvariable=self.active_mode,
            values=[
                "Mode 1: AI Auto-Solve",
                "Mode 2: Custom User Board",
                "Bonus: Interactive Play",
            ],
            state="readonly",
            width=24,
        )
        mode_selector.pack(side=tk.LEFT, padx=(0, 14))
        mode_selector.bind("<<ComboboxSelected>>", self._on_mode_changed)

        tk.Label(
            top_bar, text="Difficulty:", fg="#f5f5f5", bg="#202532", font=("Segoe UI", 10, "bold")
        ).pack(side=tk.LEFT, padx=(0, 6))

        difficulty_selector = ttk.Combobox(
            top_bar,
            textvariable=self.selected_difficulty,
            values=["Easy", "Intermediate", "Hard"],
            state="readonly",
            width=13,
        )
        difficulty_selector.pack(side=tk.LEFT, padx=(0, 10))

        self._make_button(
            top_bar, "Generate Puzzle", self._on_generate_puzzle, bg_color="#3473dc"
        ).pack(side=tk.LEFT, padx=4)

        self._make_button(
            top_bar, "Load Sample", self._on_load_sample, bg_color="#3b4459"
        ).pack(side=tk.LEFT, padx=4)

        self._make_button(
            top_bar, "Clear Board", self._on_clear_board, bg_color="#3b4459"
        ).pack(side=tk.LEFT, padx=4)

        # --- Middle Split: Left Sudoku Canvas + Right AC-3 Steps & Tree Viewer ---
        content_frame = tk.Frame(main_frame, bg="#181c26")
        content_frame.pack(fill=tk.BOTH, expand=True)

        left_panel = tk.Frame(content_frame, bg="#181c26")
        left_panel.pack(side=tk.LEFT, padx=(0, 14))

        self.cell_size_px = 56
        canvas_px = grid_size * self.cell_size_px
        self.board_canvas = tk.Canvas(
            left_panel,
            width=canvas_px,
            height=canvas_px,
            bg="#141822",
            highlightthickness=2,
            highlightbackground="#4a5568",
        )
        self.board_canvas.pack()
        self.board_canvas.bind("<Button-1>", self._on_canvas_click)
        self.root_window.bind("<Key>", self._on_key_press)

        self._draw_empty_grid_canvas()

        # Action buttons underneath the Sudoku grid
        action_bar = tk.Frame(left_panel, bg="#181c26", pady=10)
        action_bar.pack(fill=tk.X)

        self._make_button(
            action_bar, "Animate AC-3 + Solve", lambda: self._run_solver(animate=True), bg_color="#28b46e"
        ).pack(side=tk.LEFT, padx=(0, 6))

        self._make_button(
            action_bar, "Instant Solve", lambda: self._run_solver(animate=False), bg_color="#3473dc"
        ).pack(side=tk.LEFT, padx=6)

        self._make_button(
            action_bar, "Validate Board", self._on_validate_board, bg_color="#805ad5"
        ).pack(side=tk.LEFT, padx=6)

        tk.Label(
            action_bar, text="Speed (ms):", fg="#a0aab9", bg="#181c26", font=("Segoe UI", 9)
        ).pack(side=tk.LEFT, padx=(10, 4))

        tk.Spinbox(
            action_bar, from_=5, to=500, increment=10, textvariable=self.animation_speed_ms, width=5
        ).pack(side=tk.LEFT)

        # --- Right Panel: Arc Consistency Step Log & Propagation Tree ---
        right_panel = tk.Frame(content_frame, bg="#202532", padx=12, pady=10, width=540)
        right_panel.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)
        right_panel.pack_propagate(False)

        tree_header_row = tk.Frame(right_panel, bg="#202532")
        tree_header_row.pack(fill=tk.X, pady=(0, 6))

        tk.Label(
            tree_header_row,
            text="Arc Consistency (AC-3) Step Log & Tree",
            fg="#f5c82d",
            bg="#202532",
            font=("Segoe UI", 11, "bold"),
        ).pack(side=tk.LEFT)

        self._make_button(
            tree_header_row, "Export Log (.txt)", self._on_export_tree, bg_color="#3b4459"
        ).pack(side=tk.RIGHT)

        tk.Label(
            right_panel,
            text="Shows each revised arc, pruned value, updated domain, and newly enqueued arcs:",
            fg="#a0aab9",
            bg="#202532",
            font=("Segoe UI", 8),
        ).pack(anchor=tk.W, pady=(0, 6))

        tree_container = tk.Frame(right_panel, bg="#141822")
        tree_container.pack(fill=tk.BOTH, expand=True)

        y_scrollbar = tk.Scrollbar(tree_container, orient=tk.VERTICAL)
        y_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        x_scrollbar = tk.Scrollbar(tree_container, orient=tk.HORIZONTAL)
        x_scrollbar.pack(side=tk.BOTTOM, fill=tk.X)

        self.ac_tree_view = ttk.Treeview(
            tree_container,
            style="AcTree.Treeview",
            columns=("removed", "remaining_domain"),
            show="tree headings",
            yscrollcommand=y_scrollbar.set,
            xscrollcommand=x_scrollbar.set,
        )
        self.ac_tree_view.heading("#0", text="Step & Arc Checked", anchor=tk.W)
        self.ac_tree_view.heading("removed", text="Pruned", anchor=tk.CENTER)
        self.ac_tree_view.heading("remaining_domain", text="New Domain & Added Arcs", anchor=tk.W)

        self.ac_tree_view.column("#0", width=220, minwidth=170, stretch=True)
        self.ac_tree_view.column("removed", width=70, minwidth=60, anchor=tk.CENTER)
        self.ac_tree_view.column("remaining_domain", width=220, minwidth=150, anchor=tk.W)

        self.ac_tree_view.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.ac_tree_view.bind("<<TreeviewSelect>>", self._on_tree_node_selected)
        y_scrollbar.config(command=self.ac_tree_view.yview)
        x_scrollbar.config(command=self.ac_tree_view.xview)

        # Row colors inside the tree/log
        self.ac_tree_view.tag_configure("root", foreground="#63b3ed", font=("Consolas", 9, "bold"))
        self.ac_tree_view.tag_configure("singleton", foreground="#48bb78", font=("Consolas", 9, "bold"))
        self.ac_tree_view.tag_configure("guess", foreground="#f6ad55", font=("Consolas", 9, "bold"))
        self.ac_tree_view.tag_configure("backtrack", foreground="#fc8181", font=("Consolas", 9, "bold"))
        self.ac_tree_view.tag_configure("pruned", foreground="#e2e8f0")

        # Inspector label underneath the tree showing exact added arcs for the selected step
        inspector_box = tk.Label(
            right_panel,
            textvariable=self.selected_step_details,
            fg="#90cdf4",
            bg="#141822",
            font=("Consolas", 8),
            anchor=tk.W,
            justify=tk.LEFT,
            wraplength=500,
            padx=8,
            pady=6,
        )
        inspector_box.pack(fill=tk.X, pady=(6, 0))

        # --- Bottom Status & Metrics Bar ---
        bottom_bar = tk.Frame(main_frame, bg="#202532", padx=12, pady=8)
        bottom_bar.pack(fill=tk.X, pady=(10, 0))

        tk.Label(
            bottom_bar,
            textvariable=self.status_message,
            fg="#f5f5f5",
            bg="#202532",
            font=("Segoe UI", 10, "bold"),
        ).pack(anchor=tk.W)

        tk.Label(
            bottom_bar,
            textvariable=self.stats_summary,
            fg="#a0aab9",
            bg="#202532",
            font=("Segoe UI", 9),
        ).pack(anchor=tk.W, pady=(2, 0))

    def _make_button(self, parent, label_text, command_fn, bg_color="#3473dc"):
        return tk.Button(
            parent,
            text=label_text,
            command=command_fn,
            bg=bg_color,
            fg="#ffffff",
            activebackground="#4c8bf5",
            activeforeground="#ffffff",
            relief=tk.FLAT,
            font=("Segoe UI", 9, "bold"),
            padx=10,
            pady=5,
            cursor="hand2",
        )

    def _draw_empty_grid_canvas(self):
        for row_index in range(grid_size):
            for column_index in range(grid_size):
                x1 = column_index * self.cell_size_px
                y1 = row_index * self.cell_size_px
                x2 = x1 + self.cell_size_px
                y2 = y1 + self.cell_size_px

                rect_id = self.board_canvas.create_rectangle(
                    x1, y1, x2, y2, fill="#1c2230", outline="#2d3748", width=1
                )
                text_id = self.board_canvas.create_text(
                    (x1 + x2) // 2,
                    (y1 + y2) // 2,
                    text="",
                    fill="#ffffff",
                    font=("Segoe UI", 18, "bold"),
                )
                hint_id = self.board_canvas.create_text(
                    x1 + 5,
                    y1 + 4,
                    anchor=tk.NW,
                    text="",
                    fill="#718096",
                    font=("Consolas", 7),
                )

                self.cell_rectangles[(row_index, column_index)] = rect_id
                self.cell_texts[(row_index, column_index)] = text_id
                self.cell_domain_hints[(row_index, column_index)] = hint_id

        # Draw bold 3x3 subgrid divider lines
        canvas_px = grid_size * self.cell_size_px
        for line_index in range(0, grid_size + 1, box_size):
            coord = line_index * self.cell_size_px
            self.board_canvas.create_line(coord, 0, coord, canvas_px, fill="#90cdf4", width=3)
            self.board_canvas.create_line(0, coord, canvas_px, coord, fill="#90cdf4", width=3)

    def _stop_animation_if_running(self):
        if self.animation_job is not None:
            self.root_window.after_cancel(self.animation_job)
            self.animation_job = None
        self.is_animating = False

    def load_board_into_gui(self, sudoku_grid, lock_given_clues=True):
        self._stop_animation_if_running()
        self.current_grid = [row[:] for row in sudoku_grid]
        self.given_clues_mask = [
            [(sudoku_grid[r][c] != 0 and lock_given_clues) for c in range(grid_size)]
            for r in range(grid_size)
        ]
        self.selected_cell = None
        self._clear_ac_tree()
        self._refresh_board_visuals(show_domain_hints=True)

    def _find_all_board_conflicts(self):
        """Scans the entire 9x9 board and returns a set of all cells currently violating a rule."""
        all_conflicts = set()
        for row_index in range(grid_size):
            for column_index in range(grid_size):
                val = self.current_grid[row_index][column_index]
                if val != 0:
                    is_valid, _, conflicts = check_move_constraints(
                        self.current_grid, row_index, column_index, val
                    )
                    if not is_valid:
                        all_conflicts.add((row_index, column_index))
                        all_conflicts.update(conflicts)
        return all_conflicts

    def _refresh_board_visuals(
        self,
        highlight_cell=None,
        conflict_cells=None,
        is_error=False,
        show_domain_hints=False,
    ):
        if conflict_cells is None:
            conflict_cells = set()
        else:
            conflict_cells = set(conflict_cells)

        readable_domains = None
        if show_domain_hints:
            domains_map = initialize_domains(self.current_grid, apply_initial_reduction=True)
            if domains_map is not None:
                readable_domains = domains_to_readable_lists(domains_map)

        for row_index in range(grid_size):
            for column_index in range(grid_size):
                cell = (row_index, column_index)
                value = self.current_grid[row_index][column_index]
                is_given = self.given_clues_mask[row_index][column_index]

                if cell in conflict_cells or (cell == highlight_cell and is_error):
                    bg_color = "#742a2a"
                elif cell == highlight_cell:
                    bg_color = "#22543d" if value != 0 else "#2b4c7e"
                elif cell == self.selected_cell:
                    bg_color = "#2c3e50"
                elif is_given:
                    bg_color = "#252d3d"
                else:
                    bg_color = "#1c2230"

                self.board_canvas.itemconfig(self.cell_rectangles[cell], fill=bg_color)

                if value != 0:
                    text_color = "#e2e8f0" if is_given else "#48bb78"
                    if cell in conflict_cells or (cell == highlight_cell and is_error):
                        text_color = "#feb2b2"
                    self.board_canvas.itemconfig(self.cell_texts[cell], text=str(value), fill=text_color)
                    self.board_canvas.itemconfig(self.cell_domain_hints[cell], text="")
                else:
                    self.board_canvas.itemconfig(self.cell_texts[cell], text="")
                    if readable_domains and len(readable_domains[cell]) <= 4:
                        hint_str = "".join(str(d) for d in readable_domains[cell])
                        self.board_canvas.itemconfig(self.cell_domain_hints[cell], text=hint_str)
                    else:
                        self.board_canvas.itemconfig(self.cell_domain_hints[cell], text="")

    def _clear_ac_tree(self):
        for item_id in self.ac_tree_view.get_children():
            self.ac_tree_view.delete(item_id)
        self.arc_to_tree_node_id = {}
        self.active_guess_stack = []
        self.initial_ac3_root_id = ""
        self.node_id_to_step_data = {}
        self.selected_step_details.set(
            "Click any step in the AC-3 log above to inspect newly added arcs."
        )

    def _on_tree_node_selected(self, _event=None):
        selected_items = self.ac_tree_view.selection()
        if not selected_items:
            return
        step_data = self.node_id_to_step_data.get(selected_items[0])
        if not step_data:
            return

        added_arcs = step_data.get("added_arcs", [])
        if added_arcs:
            formatted_arcs = ", ".join(f"{a[0]}->{a[1]}" for a in added_arcs)
            self.selected_step_details.set(
                f"Step [{step_data['step_number']}] Added {len(added_arcs)} arcs to queue: {formatted_arcs}"
            )
        else:
            self.selected_step_details.set(
                f"Step [{step_data['step_number']}] No new arcs added (neighbors already queued)."
            )

    def _insert_tree_node(self, step_entry, scroll_to_node=True):
        """
        Inserts an AC-3 revision (with pruned values, updated domain, and added arcs),
        nested Backtracking guess, or dead-end Backtrack node into the Treeview.
        """
        step_num = step_entry["step_number"]
        event_type = step_entry.get("event_type", "ac3_revision")
        src = step_entry["source_cell"]
        tgt = step_entry["target_cell"]

        if event_type == "guess":
            parent_id = self.active_guess_stack[-1] if self.active_guess_stack else ""
            node_label = f"[{step_num}] Guess {src} = {step_entry['assigned_digit']}"
            node_id = self.ac_tree_view.insert(
                parent_id,
                tk.END,
                text=node_label,
                values=(str(step_entry["removed_digits"]), f"{{{step_entry['assigned_digit']}}} (BRANCH)"),
                open=True,
                tags=("guess",),
            )
            self.active_guess_stack.append(node_id)
            self.arc_to_tree_node_id = {(src, tgt): node_id}

        elif event_type == "backtrack":
            parent_id = self.active_guess_stack.pop() if self.active_guess_stack else ""
            reason = step_entry.get("failure_reason", "Conflict")
            node_id = self.ac_tree_view.insert(
                parent_id,
                tk.END,
                text=f"[{step_num}] BACKTRACK {src}",
                values=("UNDO", reason),
                open=True,
                tags=("backtrack",),
            )
            self.arc_to_tree_node_id = {}

        else:
            if not self.active_guess_stack and not self.initial_ac3_root_id:
                self.initial_ac3_root_id = self.ac_tree_view.insert(
                    "",
                    tk.END,
                    text="Initial AC-3 Propagation",
                    values=("—", "Root"),
                    open=True,
                    tags=("root",),
                )

            default_parent = (
                self.active_guess_stack[-1]
                if self.active_guess_stack
                else self.initial_ac3_root_id
            )
            cause_arc = step_entry.get("caused_by_arc")
            parent_node_id = self.arc_to_tree_node_id.get(cause_arc, default_parent)

            removed_str = str(step_entry["removed_digits"])
            after_str = str(step_entry["domain_after"])
            added_arcs = step_entry.get("added_arcs", [])
            added_info = f" | +{len(added_arcs)} arcs" if added_arcs else ""

            if not step_entry["domain_after"]:
                node_label = f"[{step_num}] {src}->{tgt} (EMPTY!)"
                domain_label = "[] -> DEAD END"
                row_tag = "backtrack"
            elif step_entry["became_singleton"]:
                node_label = f"[{step_num}] {src}->{tgt}"
                domain_label = f"{after_str} -> {step_entry['assigned_digit']}{added_info}"
                row_tag = "singleton"
            else:
                node_label = f"[{step_num}] {src}->{tgt}"
                domain_label = f"{after_str}{added_info}"
                row_tag = "pruned"

            node_id = self.ac_tree_view.insert(
                parent_node_id,
                tk.END,
                text=node_label,
                values=(f"-{removed_str}", domain_label),
                open=True,
                tags=(row_tag,),
            )
            self.arc_to_tree_node_id[(src, tgt)] = node_id

        self.node_id_to_step_data[node_id] = step_entry
        if scroll_to_node:
            self.ac_tree_view.see(node_id)

    def _export_treeview_lines(self, parent_id="", prefix=""):
        """Formats the Treeview hierarchy as an indented ASCII log/tree including added arcs."""
        lines = []
        children = self.ac_tree_view.get_children(parent_id)
        for index, child_id in enumerate(children):
            is_last = (index == len(children) - 1)
            connector = "└── " if is_last else "├── "
            node_text = self.ac_tree_view.item(child_id, "text")
            pruned_val, new_domain = self.ac_tree_view.item(child_id, "values")
            step_data = self.node_id_to_step_data.get(child_id, {})
            added_arcs = step_data.get("added_arcs", [])
            added_str = (
                f" | Added: [{', '.join(f'{a[0]}->{a[1]}' for a in added_arcs)}]"
                if added_arcs
                else ""
            )
            lines.append(
                f"{prefix}{connector}{node_text}  [Pruned: {pruned_val} | Status: {new_domain}{added_str}]"
            )
            child_prefix = prefix + ("    " if is_last else "│   ")
            lines.extend(self._export_treeview_lines(child_id, child_prefix))
        return lines

    def _on_export_tree(self):
        if not self.ac_tree_view.get_children():
            messagebox.showinfo("Empty Log", "Solve a puzzle first to generate the Arc Consistency log.")
            return

        file_path = filedialog.asksaveasfilename(
            defaultextension=".txt",
            filetypes=[("Text Files", "*.txt")],
            initialfile="arc_consistency_log.txt",
            title="Save Arc Consistency Log",
        )
        if not file_path:
            return

        tree_lines = self._export_treeview_lines()
        with open(file_path, "w", encoding="utf-8") as output_file:
            output_file.write("\n".join(tree_lines))

        self.status_message.set(f"Saved Arc Consistency log to {file_path}")

    # --- Event Handlers ---

    def _on_mode_changed(self, _event=None):
        mode = self.active_mode.get()
        self._stop_animation_if_running()
        if mode == "Mode 2: Custom User Board":
            self.load_board_into_gui(create_empty_grid(), lock_given_clues=False)
            self.status_message.set("Mode 2: Click cells and type 1-9 to enter your custom puzzle.")
        elif mode == "Bonus: Interactive Play":
            if sum(sum(r) for r in self.current_grid) == 0:
                puzzle, _ = generate_random_puzzle(self.selected_difficulty.get())
                self.load_board_into_gui(puzzle, lock_given_clues=True)
            self.status_message.set("Bonus Mode: Click any empty cell and enter 1-9 for live constraint checking.")
        else:
            self.status_message.set("Mode 1: Generate a puzzle and click 'Animate AC-3 + Solve' or 'Instant Solve'.")

    def _on_generate_puzzle(self):
        difficulty = self.selected_difficulty.get()
        self.status_message.set(f"Generating solvable {difficulty} puzzle...")
        self.root_window.update_idletasks()

        puzzle_grid, _ = generate_random_puzzle(difficulty)
        self.load_board_into_gui(puzzle_grid, lock_given_clues=True)
        self.status_message.set(f"Generated valid {difficulty} Sudoku puzzle.")
        self.stats_summary.set("Nodes: 0 | Backtracks: 0 | Arcs Checked: 0 | Pruned: 0 | Time: 0.00 ms")

    def _on_load_sample(self):
        self.load_board_into_gui(assignment_sample_puzzle, lock_given_clues=True)
        self.status_message.set("Loaded sample puzzle from Assignment 2 Part B.")

    def _on_clear_board(self):
        self.load_board_into_gui(create_empty_grid(), lock_given_clues=False)
        self.status_message.set("Board cleared.")
        self.stats_summary.set("Nodes: 0 | Backtracks: 0 | Arcs Checked: 0 | Pruned: 0 | Time: 0.00 ms")

    def _on_canvas_click(self, event):
        if self.is_animating:
            return
        column_index = event.x // self.cell_size_px
        row_index = event.y // self.cell_size_px
        if 0 <= row_index < grid_size and 0 <= column_index < grid_size:
            self.selected_cell = (row_index, column_index)
            all_conflicts = self._find_all_board_conflicts()
            self._refresh_board_visuals(
                highlight_cell=self.selected_cell,
                conflict_cells=all_conflicts,
                show_domain_hints=True,
            )

    def _on_key_press(self, event):
        if self.is_animating or self.selected_cell is None:
            return

        row_index, column_index = self.selected_cell
        mode = self.active_mode.get()

        if mode != "Mode 2: Custom User Board" and self.given_clues_mask[row_index][column_index]:
            self.status_message.set("That cell is a fixed initial clue and cannot be edited.")
            return

        if event.keysym in ("BackSpace", "Delete") or event.char == "0":
            self.current_grid[row_index][column_index] = 0
            if mode == "Mode 2: Custom User Board":
                self.given_clues_mask[row_index][column_index] = False
            all_conflicts = self._find_all_board_conflicts()
            self._refresh_board_visuals(
                highlight_cell=self.selected_cell,
                conflict_cells=all_conflicts,
                show_domain_hints=True,
            )
            self.status_message.set(f"Cleared cell ({row_index}, {column_index}).")
            return

        if event.char in "123456789":
            candidate_digit = int(event.char)

            if mode == "Bonus: Interactive Play":
                is_valid, violated_list, _ = check_move_constraints(
                    self.current_grid, row_index, column_index, candidate_digit
                )
                self.current_grid[row_index][column_index] = candidate_digit
                all_conflicts = self._find_all_board_conflicts()

                if is_valid:
                    self._refresh_board_visuals(
                        highlight_cell=self.selected_cell,
                        conflict_cells=all_conflicts,
                        is_error=False,
                        show_domain_hints=True,
                    )
                    all_cells_filled = all(all(val != 0 for val in row) for row in self.current_grid)
                    whole_grid_valid = (build_unit_bitmasks(self.current_grid) is not None)

                    if all_cells_filled and whole_grid_valid:
                        self.status_message.set("Congratulations! You solved the entire Sudoku puzzle!")
                    elif all_cells_filled and not whole_grid_valid:
                        self.status_message.set(
                            "Board is full, but earlier constraint conflicts remain (highlighted in red)!"
                        )
                    else:
                        self.status_message.set(
                            f"Valid move: {candidate_digit} at ({row_index}, {column_index}) satisfies all constraints."
                        )
                else:
                    self._refresh_board_visuals(
                        highlight_cell=self.selected_cell,
                        conflict_cells=all_conflicts,
                        is_error=True,
                        show_domain_hints=True,
                    )
                    violated_str = ", ".join(violated_list)
                    self.status_message.set(
                        f"CONSTRAINT VIOLATION! {candidate_digit} at ({row_index}, {column_index}) "
                        f"conflicts in: {violated_str}."
                    )

            elif mode == "Mode 2: Custom User Board":
                is_valid, violated_list, _ = check_move_constraints(
                    self.current_grid, row_index, column_index, candidate_digit
                )
                self.current_grid[row_index][column_index] = candidate_digit
                self.given_clues_mask[row_index][column_index] = True
                all_conflicts = self._find_all_board_conflicts()

                if is_valid:
                    self._refresh_board_visuals(
                        highlight_cell=self.selected_cell,
                        conflict_cells=all_conflicts,
                        show_domain_hints=True,
                    )
                    self.status_message.set(f"Added clue {candidate_digit} at ({row_index}, {column_index}).")
                else:
                    self._refresh_board_visuals(
                        highlight_cell=self.selected_cell,
                        conflict_cells=all_conflicts,
                        is_error=True,
                    )
                    self.status_message.set(
                        f"Warning: Clue {candidate_digit} conflicts in {', '.join(violated_list)}."
                    )

    def _on_validate_board(self):
        is_valid, message, _ = validate_user_puzzle(self.current_grid)
        self.status_message.set(message)
        if is_valid:
            messagebox.showinfo("Validation Passed", message)
        else:
            messagebox.showerror("Validation Failed", message)

    def _run_solver(self, animate=True):
        self._stop_animation_if_running()

        is_valid, message, _ = validate_user_puzzle(self.current_grid)
        if not is_valid:
            self.status_message.set(message)
            messagebox.showerror("Cannot Solve Board", message)
            return

        for r in range(grid_size):
            for c in range(grid_size):
                if self.current_grid[r][c] != 0:
                    self.given_clues_mask[r][c] = True

        result = solve_sudoku_csp(self.current_grid, record_trace=True)
        stats = result["stats"]
        solver_method = "Pure AC-3" if stats["solved_purely_by_ac3"] else "AC-3 + Backtracking"
        self.stats_summary.set(
            f"Method: {solver_method} | Nodes: {stats['nodes_explored']} | "
            f"Backtracks: {stats['backtracks']} | Arcs Checked: {stats['arcs_checked']} | "
            f"Pruned: {stats['values_pruned']} | Time: {stats['solve_time_ms']:.2f} ms"
        )
        self._clear_ac_tree()

        if not animate:
            for step in result["revision_history"]:
                self._insert_tree_node(step, scroll_to_node=False)
            self.current_grid = [row[:] for row in result["solved_grid"]]
            self._refresh_board_visuals(show_domain_hints=False)
            self.status_message.set(
                f"Solved via {solver_method} in {stats['solve_time_ms']:.2f} ms!"
            )
            return

        self.is_animating = True
        self.status_message.set("Animating Arc Consistency & CSP Search...")
        trace_steps = result["revision_history"]
        final_solution = result["solved_grid"]

        def animate_step(index):
            if index >= len(trace_steps):
                self.current_grid = [row[:] for row in final_solution]
                self._refresh_board_visuals(show_domain_hints=False)
                self.is_animating = False
                self.animation_job = None
                self.status_message.set(
                    f"Animation complete — Solved via {solver_method} in {stats['solve_time_ms']:.2f} ms!"
                )
                return

            step = trace_steps[index]
            event_type = step.get("event_type", "ac3_revision")
            self._insert_tree_node(step, scroll_to_node=True)
            cell = step["source_cell"]

            if event_type in ("guess", "backtrack") and "grid_snapshot" in step:
                self.current_grid = [row[:] for row in step["grid_snapshot"]]
                self._refresh_board_visuals(
                    highlight_cell=cell,
                    is_error=(event_type == "backtrack"),
                    show_domain_hints=False,
                )
            else:
                is_dead_end = len(step["domain_after"]) == 0
                if step["became_singleton"] and step["assigned_digit"] != 0:
                    self.current_grid[cell[0]][cell[1]] = step["assigned_digit"]
                self._refresh_board_visuals(
                    highlight_cell=cell,
                    is_error=is_dead_end,
                    show_domain_hints=False,
                )

            self.animation_job = self.root_window.after(
                self.animation_speed_ms.get(), lambda: animate_step(index + 1)
            )

        animate_step(0)


def launch_gui():
    root_window = tk.Tk()
    SudokuCspGui(root_window)
    root_window.mainloop()