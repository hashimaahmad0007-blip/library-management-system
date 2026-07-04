""""
library-management-system
""""
import tkinter as tk
from tkinter import ttk, messagebox
import sqlite3
from datetime import datetime, timedelta

DB_NAME = "library.db"
LOAN_DAYS = 14          # number of days a book can be borrowed
FINE_PER_DAY = 5        # fine (in currency units) per day overdue


# ----------------------------------------------------------------------
# Database Layer
# ----------------------------------------------------------------------
class Database:
    def __init__(self, db_name=DB_NAME):
        self.conn = sqlite3.connect(db_name)
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.create_tables()

    def create_tables(self):
        cur = self.conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS books (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                author TEXT NOT NULL,
                isbn TEXT UNIQUE,
                category TEXT,
                total_copies INTEGER NOT NULL DEFAULT 1,
                available_copies INTEGER NOT NULL DEFAULT 1
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS members (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT UNIQUE,
                phone TEXT
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS loans (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                book_id INTEGER NOT NULL,
                member_id INTEGER NOT NULL,
                issue_date TEXT NOT NULL,
                due_date TEXT NOT NULL,
                return_date TEXT,
                FOREIGN KEY (book_id) REFERENCES books(id),
                FOREIGN KEY (member_id) REFERENCES members(id)
            )
        """)
        self.conn.commit()

    # ---------------- Books ----------------
    def add_book(self, title, author, isbn, category, copies):
        self.conn.execute(
            "INSERT INTO books (title, author, isbn, category, total_copies, available_copies) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (title, author, isbn, category, copies, copies)
        )
        self.conn.commit()

    def update_book(self, book_id, title, author, isbn, category, total_copies):
        cur = self.conn.cursor()
        cur.execute("SELECT total_copies, available_copies FROM books WHERE id=?", (book_id,))
        old_total, old_available = cur.fetchone()
        diff = total_copies - old_total
        new_available = old_available + diff
        if new_available < 0:
            raise ValueError("Cannot reduce copies below number currently issued.")
        self.conn.execute(
            "UPDATE books SET title=?, author=?, isbn=?, category=?, total_copies=?, available_copies=? "
            "WHERE id=?",
            (title, author, isbn, category, total_copies, new_available, book_id)
        )
        self.conn.commit()

    def delete_book(self, book_id):
        cur = self.conn.cursor()
        cur.execute("SELECT COUNT(*) FROM loans WHERE book_id=? AND return_date IS NULL", (book_id,))
        if cur.fetchone()[0] > 0:
            raise ValueError("Cannot delete a book that is currently issued.")
        self.conn.execute("DELETE FROM books WHERE id=?", (book_id,))
        self.conn.commit()

    def get_books(self, search=""):
        cur = self.conn.cursor()
        if search:
            like = f"%{search}%"
            cur.execute(
                "SELECT * FROM books WHERE title LIKE ? OR author LIKE ? OR isbn LIKE ? OR category LIKE ? "
                "ORDER BY title",
                (like, like, like, like)
            )
        else:
            cur.execute("SELECT * FROM books ORDER BY title")
        return cur.fetchall()

    # ---------------- Members ----------------
    def add_member(self, name, email, phone):
        self.conn.execute(
            "INSERT INTO members (name, email, phone) VALUES (?, ?, ?)",
            (name, email, phone)
        )
        self.conn.commit()

    def update_member(self, member_id, name, email, phone):
        self.conn.execute(
            "UPDATE members SET name=?, email=?, phone=? WHERE id=?",
            (name, email, phone, member_id)
        )
        self.conn.commit()

    def delete_member(self, member_id):
        cur = self.conn.cursor()
        cur.execute("SELECT COUNT(*) FROM loans WHERE member_id=? AND return_date IS NULL", (member_id,))
        if cur.fetchone()[0] > 0:
            raise ValueError("Cannot delete a member with an active loan.")
        self.conn.execute("DELETE FROM members WHERE id=?", (member_id,))
        self.conn.commit()

    def get_members(self, search=""):
        cur = self.conn.cursor()
        if search:
            like = f"%{search}%"
            cur.execute(
                "SELECT * FROM members WHERE name LIKE ? OR email LIKE ? OR phone LIKE ? ORDER BY name",
                (like, like, like)
            )
        else:
            cur.execute("SELECT * FROM members ORDER BY name")
        return cur.fetchall()

    # ---------------- Loans ----------------
    def issue_book(self, book_id, member_id):
        cur = self.conn.cursor()
        cur.execute("SELECT available_copies FROM books WHERE id=?", (book_id,))
        row = cur.fetchone()
        if not row or row[0] <= 0:
            raise ValueError("No available copies for this book.")
        issue_date = datetime.now().strftime("%Y-%m-%d")
        due_date = (datetime.now() + timedelta(days=LOAN_DAYS)).strftime("%Y-%m-%d")
        cur.execute(
            "INSERT INTO loans (book_id, member_id, issue_date, due_date) VALUES (?, ?, ?, ?)",
            (book_id, member_id, issue_date, due_date)
        )
        cur.execute("UPDATE books SET available_copies = available_copies - 1 WHERE id=?", (book_id,))
        self.conn.commit()

    def return_book(self, loan_id):
        cur = self.conn.cursor()
        cur.execute("SELECT book_id, due_date, return_date FROM loans WHERE id=?", (loan_id,))
        row = cur.fetchone()
        if not row:
            raise ValueError("Loan record not found.")
        book_id, due_date, return_date = row
        if return_date:
            raise ValueError("This book has already been returned.")
        today = datetime.now().strftime("%Y-%m-%d")
        cur.execute("UPDATE loans SET return_date=? WHERE id=?", (today, loan_id))
        cur.execute("UPDATE books SET available_copies = available_copies + 1 WHERE id=?", (book_id,))
        self.conn.commit()

        due = datetime.strptime(due_date, "%Y-%m-%d")
        today_dt = datetime.strptime(today, "%Y-%m-%d")
        overdue_days = max(0, (today_dt - due).days)
        return overdue_days * FINE_PER_DAY

    def get_active_loans(self):
        cur = self.conn.cursor()
        cur.execute("""
            SELECT loans.id, books.title, members.name, loans.issue_date, loans.due_date
            FROM loans
            JOIN books ON loans.book_id = books.id
            JOIN members ON loans.member_id = members.id
            WHERE loans.return_date IS NULL
            ORDER BY loans.due_date
        """)
        return cur.fetchall()

    def get_stats(self):
        cur = self.conn.cursor()
        cur.execute("SELECT COUNT(*), COALESCE(SUM(total_copies),0), COALESCE(SUM(available_copies),0) FROM books")
        total_titles, total_copies, available_copies = cur.fetchone()
        cur.execute("SELECT COUNT(*) FROM members")
        total_members = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM loans WHERE return_date IS NULL")
        active_loans = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM loans WHERE return_date IS NULL AND due_date < ?",
                    (datetime.now().strftime("%Y-%m-%d"),))
        overdue_loans = cur.fetchone()[0]
        return {
            "total_titles": total_titles,
            "total_copies": total_copies,
            "available_copies": available_copies,
            "total_members": total_members,
            "active_loans": active_loans,
            "overdue_loans": overdue_loans,
        }


# ----------------------------------------------------------------------
# GUI Layer
# ----------------------------------------------------------------------
class LibraryApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Library Management System")
        self.geometry("1000x650")
        self.minsize(900, 600)
        self.db = Database()

        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        notebook = ttk.Notebook(self)
        notebook.pack(fill="both", expand=True, padx=8, pady=8)

        self.dashboard_tab = DashboardTab(notebook, self.db)
        self.books_tab = BooksTab(notebook, self.db, self.refresh_all)
        self.members_tab = MembersTab(notebook, self.db, self.refresh_all)
        self.loans_tab = LoansTab(notebook, self.db, self.refresh_all)

        notebook.add(self.dashboard_tab, text="Dashboard")
        notebook.add(self.books_tab, text="Books")
        notebook.add(self.members_tab, text="Members")
        notebook.add(self.loans_tab, text="Issue / Return")

        self.notebook = notebook
        self.notebook.bind("<<NotebookTabChanged>>", lambda e: self.refresh_all())

    def refresh_all(self):
        self.dashboard_tab.refresh()
        self.books_tab.refresh()
        self.members_tab.refresh()
        self.loans_tab.refresh()


class DashboardTab(ttk.Frame):
    def __init__(self, parent, db):
        super().__init__(parent, padding=20)
        self.db = db
        self.labels = {}

        title = ttk.Label(self, text="Library Overview", font=("Segoe UI", 16, "bold"))
        title.grid(row=0, column=0, columnspan=2, pady=(0, 20), sticky="w")

        stats = [
            ("total_titles", "Total Book Titles"),
            ("total_copies", "Total Copies"),
            ("available_copies", "Available Copies"),
            ("total_members", "Registered Members"),
            ("active_loans", "Books Currently Issued"),
            ("overdue_loans", "Overdue Loans"),
        ]
        for i, (key, label) in enumerate(stats):
            row = 1 + i // 2
            col = i % 2
            card = ttk.LabelFrame(self, text=label, padding=15)
            card.grid(row=row, column=col, padx=10, pady=10, sticky="nsew")
            value_lbl = ttk.Label(card, text="0", font=("Segoe UI", 20, "bold"))
            value_lbl.pack()
            self.labels[key] = value_lbl

        self.columnconfigure(0, weight=1)
        self.columnconfigure(1, weight=1)

        self.refresh()

    def refresh(self):
        stats = self.db.get_stats()
        for key, lbl in self.labels.items():
            lbl.config(text=str(stats[key]))


class BooksTab(ttk.Frame):
    def __init__(self, parent, db, on_change):
        super().__init__(parent, padding=10)
        self.db = db
        self.on_change = on_change
        self.selected_id = None

        # Search bar
        search_frame = ttk.Frame(self)
        search_frame.pack(fill="x", pady=(0, 10))
        ttk.Label(search_frame, text="Search:").pack(side="left")
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *a: self.refresh())
        ttk.Entry(search_frame, textvariable=self.search_var).pack(side="left", fill="x", expand=True, padx=5)

        # Table
        columns = ("id", "title", "author", "isbn", "category", "total", "available")
        self.tree = ttk.Treeview(self, columns=columns, show="headings", height=15)
        headings = ["ID", "Title", "Author", "ISBN", "Category", "Total", "Available"]
        widths = [40, 220, 150, 110, 110, 60, 80]
        for c, h, w in zip(columns, headings, widths):
            self.tree.heading(c, text=h)
            self.tree.column(c, width=w, anchor="center" if c not in ("title", "author") else "w")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self.on_select)

        # Form
        form = ttk.LabelFrame(self, text="Book Details", padding=10)
        form.pack(fill="x", pady=10)

        self.title_var = tk.StringVar()
        self.author_var = tk.StringVar()
        self.isbn_var = tk.StringVar()
        self.category_var = tk.StringVar()
        self.copies_var = tk.StringVar()

        fields = [
            ("Title", self.title_var), ("Author", self.author_var),
            ("ISBN", self.isbn_var), ("Category", self.category_var),
            ("Total Copies", self.copies_var),
        ]
        for i, (label, var) in enumerate(fields):
            ttk.Label(form, text=label).grid(row=i // 3, column=(i % 3) * 2, sticky="w", padx=5, pady=5)
            ttk.Entry(form, textvariable=var, width=20).grid(row=i // 3, column=(i % 3) * 2 + 1, sticky="w", padx=5, pady=5)

        btn_frame = ttk.Frame(self)
        btn_frame.pack(fill="x")
        ttk.Button(btn_frame, text="Add", command=self.add_book).pack(side="left", padx=5)
        ttk.Button(btn_frame, text="Update", command=self.update_book).pack(side="left", padx=5)
        ttk.Button(btn_frame, text="Delete", command=self.delete_book).pack(side="left", padx=5)
        ttk.Button(btn_frame, text="Clear", command=self.clear_form).pack(side="left", padx=5)

        self.refresh()

    def clear_form(self):
        self.selected_id = None
        for var in (self.title_var, self.author_var, self.isbn_var, self.category_var, self.copies_var):
            var.set("")
        self.tree.selection_remove(self.tree.selection())

    def on_select(self, event):
        sel = self.tree.selection()
        if not sel:
            return
        values = self.tree.item(sel[0], "values")
        self.selected_id = int(values[0])
        self.title_var.set(values[1])
        self.author_var.set(values[2])
        self.isbn_var.set(values[3])
        self.category_var.set(values[4])
        self.copies_var.set(values[5])

    def _validate_copies(self):
        try:
            copies = int(self.copies_var.get())
            if copies < 0:
                raise ValueError
            return copies
        except ValueError:
            messagebox.showerror("Invalid input", "Total Copies must be a non-negative whole number.")
            return None

    def add_book(self):
        title, author = self.title_var.get().strip(), self.author_var.get().strip()
        if not title or not author:
            messagebox.showerror("Missing data", "Title and Author are required.")
            return
        copies = self._validate_copies()
        if copies is None:
            return
        try:
            self.db.add_book(title, author, self.isbn_var.get().strip(), self.category_var.get().strip(), copies)
            self.clear_form()
            self.refresh()
            self.on_change()
        except sqlite3.IntegrityError:
            messagebox.showerror("Duplicate ISBN", "A book with this ISBN already exists.")

    def update_book(self):
        if self.selected_id is None:
            messagebox.showerror("No selection", "Select a book from the table first.")
            return
        copies = self._validate_copies()
        if copies is None:
            return
        try:
            self.db.update_book(self.selected_id, self.title_var.get().strip(), self.author_var.get().strip(),
                                 self.isbn_var.get().strip(), self.category_var.get().strip(), copies)
            self.clear_form()
            self.refresh()
            self.on_change()
        except (ValueError, sqlite3.IntegrityError) as e:
            messagebox.showerror("Error", str(e))

    def delete_book(self):
        if self.selected_id is None:
            messagebox.showerror("No selection", "Select a book from the table first.")
            return
        if not messagebox.askyesno("Confirm", "Delete this book?"):
            return
        try:
            self.db.delete_book(self.selected_id)
            self.clear_form()
            self.refresh()
            self.on_change()
        except ValueError as e:
            messagebox.showerror("Error", str(e))

    def refresh(self):
        for row in self.tree.get_children():
            self.tree.delete(row)
        for book in self.db.get_books(self.search_var.get().strip()):
            self.tree.insert("", "end", values=book)


class MembersTab(ttk.Frame):
    def __init__(self, parent, db, on_change):
        super().__init__(parent, padding=10)
        self.db = db
        self.on_change = on_change
        self.selected_id = None

        search_frame = ttk.Frame(self)
        search_frame.pack(fill="x", pady=(0, 10))
        ttk.Label(search_frame, text="Search:").pack(side="left")
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *a: self.refresh())
        ttk.Entry(search_frame, textvariable=self.search_var).pack(side="left", fill="x", expand=True, padx=5)

        columns = ("id", "name", "email", "phone")
        self.tree = ttk.Treeview(self, columns=columns, show="headings", height=15)
        headings = ["ID", "Name", "Email", "Phone"]
        widths = [40, 200, 220, 140]
        for c, h, w in zip(columns, headings, widths):
            self.tree.heading(c, text=h)
            self.tree.column(c, width=w, anchor="center" if c in ("id",) else "w")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self.on_select)

        form = ttk.LabelFrame(self, text="Member Details", padding=10)
        form.pack(fill="x", pady=10)

        self.name_var = tk.StringVar()
        self.email_var = tk.StringVar()
        self.phone_var = tk.StringVar()

        fields = [("Name", self.name_var), ("Email", self.email_var), ("Phone", self.phone_var)]
        for i, (label, var) in enumerate(fields):
            ttk.Label(form, text=label).grid(row=0, column=i * 2, sticky="w", padx=5, pady=5)
            ttk.Entry(form, textvariable=var, width=22).grid(row=0, column=i * 2 + 1, sticky="w", padx=5, pady=5)

        btn_frame = ttk.Frame(self)
        btn_frame.pack(fill="x")
        ttk.Button(btn_frame, text="Add", command=self.add_member).pack(side="left", padx=5)
        ttk.Button(btn_frame, text="Update", command=self.update_member).pack(side="left", padx=5)
        ttk.Button(btn_frame, text="Delete", command=self.delete_member).pack(side="left", padx=5)
        ttk.Button(btn_frame, text="Clear", command=self.clear_form).pack(side="left", padx=5)

        self.refresh()

    def clear_form(self):
        self.selected_id = None
        for var in (self.name_var, self.email_var, self.phone_var):
            var.set("")
        self.tree.selection_remove(self.tree.selection())

    def on_select(self, event):
        sel = self.tree.selection()
        if not sel:
            return
        values = self.tree.item(sel[0], "values")
        self.selected_id = int(values[0])
        self.name_var.set(values[1])
        self.email_var.set(values[2])
        self.phone_var.set(values[3])

    def add_member(self):
        name = self.name_var.get().strip()
        if not name:
            messagebox.showerror("Missing data", "Name is required.")
            return
        try:
            self.db.add_member(name, self.email_var.get().strip(), self.phone_var.get().strip())
            self.clear_form()
            self.refresh()
            self.on_change()
        except sqlite3.IntegrityError:
            messagebox.showerror("Duplicate email", "A member with this email already exists.")

    def update_member(self):
        if self.selected_id is None:
            messagebox.showerror("No selection", "Select a member from the table first.")
            return
        try:
            self.db.update_member(self.selected_id, self.name_var.get().strip(),
                                   self.email_var.get().strip(), self.phone_var.get().strip())
            self.clear_form()
            self.refresh()
            self.on_change()
        except sqlite3.IntegrityError:
            messagebox.showerror("Duplicate email", "A member with this email already exists.")

    def delete_member(self):
        if self.selected_id is None:
            messagebox.showerror("No selection", "Select a member from the table first.")
            return
        if not messagebox.askyesno("Confirm", "Delete this member?"):
            return
        try:
            self.db.delete_member(self.selected_id)
            self.clear_form()
            self.refresh()
            self.on_change()
        except ValueError as e:
            messagebox.showerror("Error", str(e))

    def refresh(self):
        for row in self.tree.get_children():
            self.tree.delete(row)
        for member in self.db.get_members(self.search_var.get().strip()):
            self.tree.insert("", "end", values=member)


class LoansTab(ttk.Frame):
    def __init__(self, parent, db, on_change):
        super().__init__(parent, padding=10)
        self.db = db
        self.on_change = on_change

        issue_frame = ttk.LabelFrame(self, text="Issue a Book", padding=10)
        issue_frame.pack(fill="x", pady=(0, 10))

        ttk.Label(issue_frame, text="Book:").grid(row=0, column=0, padx=5, pady=5, sticky="w")
        self.book_combo = ttk.Combobox(issue_frame, state="readonly", width=40)
        self.book_combo.grid(row=0, column=1, padx=5, pady=5, sticky="w")

        ttk.Label(issue_frame, text="Member:").grid(row=0, column=2, padx=5, pady=5, sticky="w")
        self.member_combo = ttk.Combobox(issue_frame, state="readonly", width=30)
        self.member_combo.grid(row=0, column=3, padx=5, pady=5, sticky="w")

        ttk.Button(issue_frame, text="Issue Book", command=self.issue_book).grid(row=0, column=4, padx=10)

        loans_frame = ttk.LabelFrame(self, text="Currently Issued Books", padding=10)
        loans_frame.pack(fill="both", expand=True)

        columns = ("id", "title", "member", "issue_date", "due_date", "status")
        self.tree = ttk.Treeview(loans_frame, columns=columns, show="headings", height=15)
        headings = ["Loan ID", "Book", "Member", "Issue Date", "Due Date", "Status"]
        widths = [60, 220, 160, 100, 100, 90]
        for c, h, w in zip(columns, headings, widths):
            self.tree.heading(c, text=h)
            self.tree.column(c, width=w, anchor="center" if c in ("id", "issue_date", "due_date", "status") else "w")
        self.tree.pack(fill="both", expand=True)

        ttk.Button(loans_frame, text="Return Selected Book", command=self.return_book).pack(pady=8)

        self._book_map = {}
        self._member_map = {}
        self.refresh()

    def issue_book(self):
        book_label = self.book_combo.get()
        member_label = self.member_combo.get()
        if not book_label or not member_label:
            messagebox.showerror("Missing selection", "Select both a book and a member.")
            return
        book_id = self._book_map.get(book_label)
        member_id = self._member_map.get(member_label)
        try:
            self.db.issue_book(book_id, member_id)
            self.refresh()
            self.on_change()
            messagebox.showinfo("Success", "Book issued successfully.")
        except ValueError as e:
            messagebox.showerror("Error", str(e))

    def return_book(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showerror("No selection", "Select a loan from the table first.")
            return
        loan_id = int(self.tree.item(sel[0], "values")[0])
        try:
            fine = self.db.return_book(loan_id)
            self.refresh()
            self.on_change()
            if fine > 0:
                messagebox.showinfo("Returned", f"Book returned. Overdue fine: {fine}")
            else:
                messagebox.showinfo("Returned", "Book returned on time. No fine.")
        except ValueError as e:
            messagebox.showerror("Error", str(e))

    def refresh(self):
        # Refresh dropdowns
        books = self.db.get_books()
        self._book_map = {}
        book_labels = []
        for b in books:
            book_id, title, author, isbn, category, total, available = b
            if available > 0:
                label = f"{title} by {author} ({available} available)"
                self._book_map[label] = book_id
                book_labels.append(label)
        self.book_combo["values"] = book_labels
        if self.book_combo.get() not in book_labels:
            self.book_combo.set("")

        members = self.db.get_members()
        self._member_map = {}
        member_labels = []
        for m in members:
            member_id, name, email, phone = m
            label = f"{name} ({email})" if email else name
            self._member_map[label] = member_id
            member_labels.append(label)
        self.member_combo["values"] = member_labels
        if self.member_combo.get() not in member_labels:
            self.member_combo.set("")

        # Refresh loan table
        for row in self.tree.get_children():
            self.tree.delete(row)
        today = datetime.now().strftime("%Y-%m-%d")
        for loan in self.db.get_active_loans():
            loan_id, title, member, issue_date, due_date = loan
            status = "Overdue" if due_date < today else "On Time"
            self.tree.insert("", "end", values=(loan_id, title, member, issue_date, due_date, status))


if __name__ == "__main__":
    app = LibraryApp()
    app.mainloop()
