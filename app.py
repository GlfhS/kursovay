from flask import Flask, render_template, request, redirect, url_for, flash, send_from_directory
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import sqlite3
import os
from datetime import datetime
from functools import wraps

app = Flask(__name__)
app.secret_key = 'your-secret-key-change-this-12345'
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024
app.config['SESSION_PERMANENT'] = True
app.config['PERMANENT_SESSION_LIFETIME'] = 3600 * 24 * 7

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# ========== РАБОТА С БАЗОЙ ДАННЫХ ==========
def get_db():
    conn = sqlite3.connect('database.db')
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    c = conn.cursor()
    
    c.execute('''CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        full_name TEXT NOT NULL,
        role TEXT NOT NULL
    )''')
    
    c.execute('''CREATE TABLE IF NOT EXISTS groups (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE NOT NULL
    )''')
    
    c.execute('''CREATE TABLE IF NOT EXISTS disciplines (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE NOT NULL
    )''')
    
    c.execute('''CREATE TABLE IF NOT EXISTS students (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        group_id INTEGER NOT NULL,
        FOREIGN KEY (user_id) REFERENCES users(id),
        FOREIGN KEY (group_id) REFERENCES groups(id)
    )''')
    
    c.execute('''CREATE TABLE IF NOT EXISTS teacher_assignments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        teacher_id INTEGER NOT NULL,
        group_id INTEGER NOT NULL,
        discipline_id INTEGER NOT NULL,
        FOREIGN KEY (teacher_id) REFERENCES users(id),
        FOREIGN KEY (group_id) REFERENCES groups(id),
        FOREIGN KEY (discipline_id) REFERENCES disciplines(id)
    )''')
    
    c.execute('''CREATE TABLE IF NOT EXISTS lab_works (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        description TEXT,
        deadline TEXT,
        max_score INTEGER DEFAULT 10,
        file_path TEXT,
        group_id INTEGER NOT NULL,
        discipline_id INTEGER NOT NULL,
        created_by INTEGER,
        allow_resubmit INTEGER DEFAULT 1,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (group_id) REFERENCES groups(id),
        FOREIGN KEY (discipline_id) REFERENCES disciplines(id),
        FOREIGN KEY (created_by) REFERENCES users(id)
    )''')
    
    c.execute('''CREATE TABLE IF NOT EXISTS submissions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        lab_work_id INTEGER NOT NULL,
        student_id INTEGER NOT NULL,
        file_path TEXT,
        submitted_at TEXT DEFAULT CURRENT_TIMESTAMP,
        score INTEGER,
        feedback TEXT,
        checked_by INTEGER,
        checked_at TEXT,
        FOREIGN KEY (lab_work_id) REFERENCES lab_works(id),
        FOREIGN KEY (student_id) REFERENCES users(id),
        FOREIGN KEY (checked_by) REFERENCES users(id)
    )''')
    
    try:
        c.execute('ALTER TABLE lab_works ADD COLUMN allow_resubmit INTEGER DEFAULT 1')
    except:
        pass
    try:
        c.execute('ALTER TABLE submissions ADD COLUMN checked_by INTEGER')
    except:
        pass
    try:
        c.execute('ALTER TABLE submissions ADD COLUMN checked_at TEXT')
    except:
        pass
    
    admin = c.execute("SELECT * FROM users WHERE username = 'admin'").fetchone()
    if admin:
        conn.close()
        return
    
    c.execute("INSERT INTO users (username, password, full_name, role) VALUES (?, ?, ?, ?)",
              ('admin', generate_password_hash('admin123'), 'Администратор', 'admin'))
    
    c.execute("INSERT INTO groups (name) VALUES ('ИВТ-31')")
    c.execute("INSERT INTO disciplines (name) VALUES ('Объектно-ориентированное программирование')")
    c.execute("INSERT INTO users (username, password, full_name, role) VALUES (?, ?, ?, ?)",
              ('teacher', generate_password_hash('teacher123'), 'Петров Александр Владимирович', 'teacher'))
    c.execute("INSERT INTO users (username, password, full_name, role) VALUES (?, ?, ?, ?)",
              ('student', generate_password_hash('student123'), 'Иванов Иван', 'student'))
    
    student = c.execute("SELECT id FROM users WHERE username = 'student'").fetchone()
    group = c.execute("SELECT id FROM groups WHERE name = 'ИВТ-31'").fetchone()
    c.execute("INSERT INTO students (user_id, group_id) VALUES (?, ?)", (student['id'], group['id']))
    
    teacher = c.execute("SELECT id FROM users WHERE username = 'teacher'").fetchone()
    disc = c.execute("SELECT id FROM disciplines WHERE name = 'Объектно-ориентированное программирование'").fetchone()
    c.execute("INSERT INTO teacher_assignments (teacher_id, group_id, discipline_id) VALUES (?, ?, ?)", 
              (teacher['id'], group['id'], disc['id']))
    
    conn.commit()
    conn.close()
    
    print("База данных создана!")
    print("Логины: admin/admin123, teacher/teacher123, student/student123")

class User(UserMixin):
    def __init__(self, id, username, full_name, role):
        self.id = id
        self.username = username
        self.full_name = full_name
        self.role = role

@login_manager.user_loader
def load_user(user_id):
    conn = get_db()
    user = conn.execute('SELECT * FROM users WHERE id = ?', (user_id,)).fetchone()
    conn.close()
    if user:
        return User(user['id'], user['username'], user['full_name'], user['role'])
    return None

def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role != 'admin':
            flash('Доступ запрещён. Нужны права администратора.', 'danger')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated

def teacher_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role not in ['teacher', 'admin']:
            flash('Доступ запрещён. Нужны права преподавателя.', 'danger')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated

def student_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role not in ['student', 'admin']:
            flash('Доступ запрещён. Нужны права студента.', 'danger')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated

def teacher_of_group_discipline(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        group_id = kwargs.get('group_id')
        discipline_id = kwargs.get('discipline_id')
        if group_id and discipline_id and current_user.role == 'teacher':
            conn = get_db()
            assigned = conn.execute('SELECT * FROM teacher_assignments WHERE teacher_id = ? AND group_id = ? AND discipline_id = ?',
                                    (current_user.id, group_id, discipline_id)).fetchone()
            conn.close()
            if not assigned:
                flash('У вас нет доступа к этой группе и дисциплине', 'danger')
                return redirect(url_for('teacher_dashboard'))
        return f(*args, **kwargs)
    return decorated

# ========== ОСНОВНЫЕ МАРШРУТЫ ==========
@app.route('/')
def index():
    if current_user.is_authenticated:
        if current_user.role == 'admin':
            return redirect(url_for('admin_dashboard'))
        elif current_user.role == 'teacher':
            return redirect(url_for('teacher_dashboard'))
        else:
            return redirect(url_for('student_dashboard'))
    return render_template('index.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        conn = get_db()
        user = conn.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
        conn.close()
        
        if user and check_password_hash(user['password'], password):
            user_obj = User(user['id'], user['username'], user['full_name'], user['role'])
            login_user(user_obj, remember=True)
            flash(f'Добро пожаловать, {user["full_name"]}!', 'success')
            return redirect(url_for('index'))
        else:
            flash('Неверный логин или пароль', 'danger')
    
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Вы вышли из системы', 'info')
    return redirect(url_for('index'))

# ========== АДМИН ==========
@app.route('/admin')
@admin_required
def admin_dashboard():
    conn = get_db()
    groups = conn.execute('SELECT * FROM groups').fetchall()
    disciplines = conn.execute('SELECT * FROM disciplines').fetchall()
    teachers = conn.execute('SELECT * FROM users WHERE role = "teacher"').fetchall()
    students = conn.execute('SELECT u.*, g.name as group_name FROM users u JOIN students s ON u.id = s.user_id JOIN groups g ON s.group_id = g.id').fetchall()
    conn.close()
    return render_template('admin_dashboard.html', groups=groups, disciplines=disciplines, teachers=teachers, students=students)

@app.route('/admin/groups', methods=['GET', 'POST'])
@admin_required
def admin_groups():
    conn = get_db()
    if request.method == 'POST':
        name = request.form['name']
        conn.execute('INSERT INTO groups (name) VALUES (?)', (name,))
        conn.commit()
        flash('Группа создана', 'success')
        return redirect(url_for('admin_groups'))
    
    groups = conn.execute('SELECT g.*, COUNT(s.id) as student_count FROM groups g LEFT JOIN students s ON g.id = s.group_id GROUP BY g.id').fetchall()
    conn.close()
    return render_template('admin_groups.html', groups=groups)

@app.route('/admin/delete_group/<int:group_id>')
@admin_required
def delete_group(group_id):
    conn = get_db()
    conn.execute('DELETE FROM groups WHERE id = ?', (group_id,))
    conn.commit()
    conn.close()
    flash('Группа удалена', 'success')
    return redirect(url_for('admin_groups'))

@app.route('/admin/disciplines', methods=['GET', 'POST'])
@admin_required
def admin_disciplines():
    conn = get_db()
    if request.method == 'POST':
        name = request.form['name']
        conn.execute('INSERT INTO disciplines (name) VALUES (?)', (name,))
        conn.commit()
        flash('Дисциплина создана', 'success')
        return redirect(url_for('admin_disciplines'))
    
    disciplines = conn.execute('SELECT * FROM disciplines').fetchall()
    conn.close()
    return render_template('admin_disciplines.html', disciplines=disciplines)

@app.route('/admin/delete_discipline/<int:disc_id>')
@admin_required
def delete_discipline(disc_id):
    conn = get_db()
    conn.execute('DELETE FROM disciplines WHERE id = ?', (disc_id,))
    conn.commit()
    conn.close()
    flash('Дисциплина удалена', 'success')
    return redirect(url_for('admin_disciplines'))

@app.route('/admin/students', methods=['GET', 'POST'])
@admin_required
def admin_students():
    conn = get_db()
    if request.method == 'POST':
        username = request.form['username']
        password = generate_password_hash(request.form['password'])
        full_name = request.form['full_name']
        group_id = request.form['group_id']
        
        conn.execute('INSERT INTO users (username, password, full_name, role) VALUES (?, ?, ?, ?)',
                     (username, password, full_name, 'student'))
        user_id = conn.execute('SELECT last_insert_rowid()').fetchone()[0]
        conn.execute('INSERT INTO students (user_id, group_id) VALUES (?, ?)', (user_id, group_id))
        conn.commit()
        flash('Студент добавлен', 'success')
        return redirect(url_for('admin_students'))
    
    groups = conn.execute('SELECT * FROM groups').fetchall()
    students = conn.execute('SELECT u.id, u.username, u.full_name, g.name as group_name FROM users u JOIN students s ON u.id = s.user_id JOIN groups g ON s.group_id = g.id').fetchall()
    conn.close()
    return render_template('admin_students.html', groups=groups, students=students)

@app.route('/admin/delete_student/<int:student_id>')
@admin_required
def delete_student(student_id):
    conn = get_db()
    conn.execute('DELETE FROM students WHERE user_id = ?', (student_id,))
    conn.execute('DELETE FROM users WHERE id = ?', (student_id,))
    conn.commit()
    conn.close()
    flash('Студент удалён', 'success')
    return redirect(url_for('admin_students'))

@app.route('/admin/teachers', methods=['GET', 'POST'])
@admin_required
def admin_teachers():
    conn = get_db()
    if request.method == 'POST':
        username = request.form['username']
        password = generate_password_hash(request.form['password'])
        full_name = request.form['full_name']
        
        conn.execute('INSERT INTO users (username, password, full_name, role) VALUES (?, ?, ?, ?)',
                     (username, password, full_name, 'teacher'))
        conn.commit()
        flash('Преподаватель добавлен', 'success')
        return redirect(url_for('admin_teachers'))
    
    teachers = conn.execute('SELECT * FROM users WHERE role = "teacher"').fetchall()
    conn.close()
    return render_template('admin_teachers.html', teachers=teachers)

@app.route('/admin/delete_teacher/<int:teacher_id>')
@admin_required
def delete_teacher(teacher_id):
    conn = get_db()
    conn.execute('DELETE FROM users WHERE id = ?', (teacher_id,))
    conn.commit()
    conn.close()
    flash('Преподаватель удалён', 'success')
    return redirect(url_for('admin_teachers'))

@app.route('/admin/assignments', methods=['GET', 'POST'])
@admin_required
def admin_assignments():
    conn = get_db()
    if request.method == 'POST':
        teacher_id = request.form['teacher_id']
        group_id = request.form['group_id']
        discipline_id = request.form['discipline_id']
        
        existing = conn.execute('SELECT * FROM teacher_assignments WHERE teacher_id = ? AND group_id = ? AND discipline_id = ?',
                                (teacher_id, group_id, discipline_id)).fetchone()
        if existing:
            flash('Это назначение уже существует', 'warning')
        else:
            conn.execute('INSERT INTO teacher_assignments (teacher_id, group_id, discipline_id) VALUES (?, ?, ?)',
                         (teacher_id, group_id, discipline_id))
            conn.commit()
            flash('Преподаватель назначен', 'success')
        return redirect(url_for('admin_assignments'))
    
    teachers = conn.execute('SELECT id, full_name, username FROM users WHERE role = "teacher"').fetchall()
    groups = conn.execute('SELECT * FROM groups').fetchall()
    disciplines = conn.execute('SELECT * FROM disciplines').fetchall()
    assignments = conn.execute('SELECT ta.id, u.full_name as teacher_name, g.name as group_name, d.name as discipline_name FROM teacher_assignments ta JOIN users u ON ta.teacher_id = u.id JOIN groups g ON ta.group_id = g.id JOIN disciplines d ON ta.discipline_id = d.id').fetchall()
    conn.close()
    return render_template('admin_assignments.html', teachers=teachers, groups=groups, disciplines=disciplines, assignments=assignments)

@app.route('/admin/delete_assignment/<int:assig_id>')
@admin_required
def delete_assignment(assig_id):
    conn = get_db()
    conn.execute('DELETE FROM teacher_assignments WHERE id = ?', (assig_id,))
    conn.commit()
    conn.close()
    flash('Назначение удалено', 'success')
    return redirect(url_for('admin_assignments'))

@app.route('/admin/reset_password/<int:user_id>', methods=['POST'])
@admin_required
def admin_reset_password(user_id):
    new_password = request.form.get('new_password', 'newpass123')
    conn = get_db()
    conn.execute('UPDATE users SET password = ? WHERE id = ?', 
                 (generate_password_hash(new_password), user_id))
    conn.commit()
    conn.close()
    flash(f'Пароль сброшен на: {new_password}', 'success')
    return redirect(request.referrer or url_for('admin_dashboard'))

# ========== ПРЕПОДАВАТЕЛЬ ==========
@app.route('/teacher')
@teacher_required
def teacher_dashboard():
    conn = get_db()
    assignments = conn.execute('SELECT ta.id, g.id as group_id, g.name as group_name, d.id as discipline_id, d.name as discipline_name FROM teacher_assignments ta JOIN groups g ON ta.group_id = g.id JOIN disciplines d ON ta.discipline_id = d.id WHERE ta.teacher_id = ?', (current_user.id,)).fetchall()
    conn.close()
    return render_template('teacher_dashboard.html', assignments=assignments)

@app.route('/teacher/labs/<int:group_id>/<int:discipline_id>')
@teacher_required
@teacher_of_group_discipline
def teacher_labs(group_id, discipline_id):
    conn = get_db()
    lab_works = conn.execute('SELECT l.*, u.full_name as author_name FROM lab_works l LEFT JOIN users u ON l.created_by = u.id WHERE l.group_id = ? AND l.discipline_id = ? ORDER BY l.created_at DESC', (group_id, discipline_id)).fetchall()
    group = conn.execute('SELECT name FROM groups WHERE id = ?', (group_id,)).fetchone()
    discipline = conn.execute('SELECT name FROM disciplines WHERE id = ?', (discipline_id,)).fetchone()
    conn.close()
    return render_template('teacher_labs.html', lab_works=lab_works, group=group, discipline=discipline, group_id=group_id, discipline_id=discipline_id)

@app.route('/teacher/create_lab/<int:group_id>/<int:discipline_id>', methods=['GET', 'POST'])
@teacher_required
@teacher_of_group_discipline
def create_lab(group_id, discipline_id):
    if request.method == 'POST':
        title = request.form['title']
        description = request.form['description']
        deadline = request.form['deadline']
        max_score = request.form['max_score']
        allow_resubmit = 1 if request.form.get('allow_resubmit') else 0
        
        file = request.files.get('file')
        file_path = None
        if file and file.filename:
            filename = secure_filename(f"{title}_{file.filename}")
            file_path = os.path.join('uploads', filename)
            file.save(file_path)
        
        conn = get_db()
        conn.execute('INSERT INTO lab_works (title, description, deadline, max_score, file_path, group_id, discipline_id, created_by, allow_resubmit) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
                     (title, description, deadline, max_score, file_path, group_id, discipline_id, current_user.id, allow_resubmit))
        conn.commit()
        conn.close()
        flash('Лабораторная работа создана', 'success')
        return redirect(url_for('teacher_labs', group_id=group_id, discipline_id=discipline_id))
    
    return render_template('teacher_create_lab.html', group_id=group_id, discipline_id=discipline_id)

@app.route('/teacher/check/<int:lab_id>')
@teacher_required
def teacher_check_lab(lab_id):
    conn = get_db()
    
    lab = conn.execute('SELECT * FROM lab_works WHERE id = ?', (lab_id,)).fetchone()
    if not lab:
        flash('Лабораторная работа не найдена', 'danger')
        return redirect(url_for('teacher_dashboard'))
    
    assigned = conn.execute('SELECT * FROM teacher_assignments WHERE teacher_id = ? AND group_id = ? AND discipline_id = ?',
                            (current_user.id, lab['group_id'], lab['discipline_id'])).fetchone()
    if not assigned and current_user.role != 'admin':
        flash('Доступ запрещён', 'danger')
        return redirect(url_for('teacher_dashboard'))
    
    students = conn.execute('SELECT u.id, u.full_name FROM users u JOIN students s ON u.id = s.user_id WHERE s.group_id = ?', (lab['group_id'],)).fetchall()
    submissions = conn.execute('SELECT s.*, u.full_name as student_name, t.full_name as checker_name FROM submissions s JOIN users u ON s.student_id = u.id LEFT JOIN users t ON s.checked_by = t.id WHERE s.lab_work_id = ?', (lab_id,)).fetchall()
    submitted_dict = {sub['student_id']: sub for sub in submissions}
    
    conn.close()
    return render_template('teacher_check_lab.html', lab=lab, students=students, submitted_students=submitted_dict)

@app.route('/uploads/<filename>')
def uploaded_file(filename):
    safe_filename = filename.split('/')[-1].split('\\')[-1]
    return send_from_directory(app.config['UPLOAD_FOLDER'], safe_filename)

@app.route('/teacher/grade/<int:submission_id>', methods=['GET', 'POST'])
@teacher_required
def teacher_grade(submission_id):
    conn = get_db()
    submission = conn.execute('SELECT s.*, l.title, l.max_score, l.allow_resubmit, l.group_id, l.discipline_id, u.full_name as student_name, t.full_name as checked_by_name FROM submissions s JOIN lab_works l ON s.lab_work_id = l.id JOIN users u ON s.student_id = u.id LEFT JOIN users t ON s.checked_by = t.id WHERE s.id = ?', (submission_id,)).fetchone()
    
    if not submission:
        flash('Сдача не найдена', 'danger')
        return redirect(url_for('teacher_dashboard'))
    
    assigned = conn.execute('SELECT * FROM teacher_assignments WHERE teacher_id = ? AND group_id = ? AND discipline_id = ?',
                            (current_user.id, submission['group_id'], submission['discipline_id'])).fetchone()
    if not assigned and current_user.role != 'admin':
        flash('Доступ запрещён', 'danger')
        return redirect(url_for('teacher_dashboard'))
    
    if request.method == 'POST':
        score = request.form['score']
        feedback = request.form['feedback']
        
        conn.execute('UPDATE submissions SET score = ?, feedback = ?, checked_by = ?, checked_at = ? WHERE id = ?',
                     (score, feedback, current_user.id, datetime.now().strftime('%Y-%m-%d %H:%M:%S'), submission_id))
        conn.commit()
        conn.close()
        flash(f'Оценка сохранена. Проверил: {current_user.full_name}', 'success')
        return redirect(url_for('teacher_check_lab', lab_id=submission['lab_work_id']))
    
    conn.close()
    return render_template('teacher_grade.html', submission=submission)

# ========== РЕДАКТИРОВАНИЕ И УДАЛЕНИЕ ЛАБ ==========
@app.route('/teacher/edit_lab/<int:lab_id>/<int:group_id>/<int:discipline_id>', methods=['GET', 'POST'])
@teacher_required
@teacher_of_group_discipline
def edit_lab(lab_id, group_id, discipline_id):
    conn = get_db()
    
    lab = conn.execute('SELECT * FROM lab_works WHERE id = ?', (lab_id,)).fetchone()
    if not lab:
        flash('Лабораторная работа не найдена', 'danger')
        return redirect(url_for('teacher_labs', group_id=group_id, discipline_id=discipline_id))
    
    assigned = conn.execute('SELECT * FROM teacher_assignments WHERE teacher_id = ? AND group_id = ? AND discipline_id = ?',
                            (current_user.id, group_id, discipline_id)).fetchone()
    if not assigned and current_user.role != 'admin':
        flash('Доступ запрещён', 'danger')
        return redirect(url_for('teacher_dashboard'))
    
    if request.method == 'POST':
        title = request.form['title']
        description = request.form['description']
        deadline = request.form['deadline']
        max_score = request.form['max_score']
        allow_resubmit = 1 if request.form.get('allow_resubmit') else 0
        
        file = request.files.get('file')
        file_path = lab['file_path']
        if file and file.filename:
            filename = secure_filename(f"{title}_{file.filename}")
            file_path = os.path.join('uploads', filename)
            file.save(file_path)
        
        conn.execute('UPDATE lab_works SET title = ?, description = ?, deadline = ?, max_score = ?, file_path = ?, allow_resubmit = ? WHERE id = ?',
                     (title, description, deadline, max_score, file_path, allow_resubmit, lab_id))
        conn.commit()
        conn.close()
        flash('Лабораторная работа обновлена', 'success')
        return redirect(url_for('teacher_labs', group_id=group_id, discipline_id=discipline_id))
    
    conn.close()
    return render_template('edit_lab.html', lab=lab, group_id=group_id, discipline_id=discipline_id)

@app.route('/teacher/delete_lab/<int:lab_id>/<int:group_id>/<int:discipline_id>')
@teacher_required
@teacher_of_group_discipline
def delete_lab(lab_id, group_id, discipline_id):
    conn = get_db()
    
    assigned = conn.execute('SELECT * FROM teacher_assignments WHERE teacher_id = ? AND group_id = ? AND discipline_id = ?',
                            (current_user.id, group_id, discipline_id)).fetchone()
    if not assigned and current_user.role != 'admin':
        flash('Доступ запрещён', 'danger')
        return redirect(url_for('teacher_dashboard'))
    
    conn.execute('DELETE FROM submissions WHERE lab_work_id = ?', (lab_id,))
    conn.execute('DELETE FROM lab_works WHERE id = ?', (lab_id,))
    conn.commit()
    conn.close()
    
    flash('Лабораторная работа удалена', 'success')
    return redirect(url_for('teacher_labs', group_id=group_id, discipline_id=discipline_id))

# ========== СТУДЕНТ ==========
@app.route('/student')
@student_required
def student_dashboard():
    conn = get_db()
    
    student_group = conn.execute('SELECT s.group_id, g.name as group_name FROM students s JOIN groups g ON s.group_id = g.id WHERE s.user_id = ?', (current_user.id,)).fetchone()
    
    if not student_group:
        flash('Вы не привязаны к группе. Обратитесь к администратору.', 'warning')
        return render_template('student_dashboard.html', disciplines_by_lab={}, group_name='Не назначена')
    
    labs = conn.execute('SELECT l.*, d.name as discipline_name, (SELECT score FROM submissions WHERE lab_work_id = l.id AND student_id = ?) as my_score, (SELECT feedback FROM submissions WHERE lab_work_id = l.id AND student_id = ?) as feedback, (SELECT id FROM submissions WHERE lab_work_id = l.id AND student_id = ?) as submitted, (SELECT full_name FROM users WHERE id = (SELECT checked_by FROM submissions WHERE lab_work_id = l.id AND student_id = ?)) as checked_by, (SELECT checked_at FROM submissions WHERE lab_work_id = l.id AND student_id = ?) as checked_at, (SELECT full_name FROM users WHERE id = l.created_by) as author_name FROM lab_works l JOIN disciplines d ON l.discipline_id = d.id WHERE l.group_id = ? ORDER BY d.name, l.created_at DESC', (current_user.id, current_user.id, current_user.id, current_user.id, current_user.id, student_group['group_id'])).fetchall()
    
    disciplines_by_lab = {}
    for lab in labs:
        disc_name = lab['discipline_name']
        if disc_name not in disciplines_by_lab:
            disciplines_by_lab[disc_name] = []
        disciplines_by_lab[disc_name].append(lab)
    
    conn.close()
    return render_template('student_dashboard.html', disciplines_by_lab=disciplines_by_lab, group_name=student_group['group_name'])

@app.route('/student/submit/<int:lab_id>', methods=['GET', 'POST'])
@student_required
def student_submit(lab_id):
    conn = get_db()
    
    lab = conn.execute('SELECT * FROM lab_works WHERE id = ?', (lab_id,)).fetchone()
    if not lab:
        flash('Лабораторная работа не найдена', 'danger')
        return redirect(url_for('student_dashboard'))
    
    student_group = conn.execute('SELECT group_id FROM students WHERE user_id = ?', (current_user.id,)).fetchone()
    if not student_group or student_group['group_id'] != lab['group_id']:
        flash('Доступ запрещён', 'danger')
        return redirect(url_for('student_dashboard'))
    
    if lab['deadline'] and datetime.now() > datetime.strptime(lab['deadline'], '%Y-%m-%d'):
        flash('Дедлайн прошёл!', 'danger')
        return redirect(url_for('student_dashboard'))
    
    existing = conn.execute('SELECT id, score, checked_by FROM submissions WHERE lab_work_id = ? AND student_id = ?',
                            (lab_id, current_user.id)).fetchone()
    
    if request.method == 'POST':
        file = request.files.get('file')
        file_path = None
        if file and file.filename:
            filename = secure_filename(f"{current_user.id}_{lab_id}_{file.filename}")
            file_path = os.path.join('uploads', filename)
            file.save(file_path)
        
        if existing:
            if existing['score'] is not None and lab['allow_resubmit'] == 0:
                flash('Эта работа уже проверена. Повторная сдача запрещена преподавателем.', 'danger')
                return redirect(url_for('student_dashboard'))
            conn.execute('UPDATE submissions SET file_path = ?, submitted_at = CURRENT_TIMESTAMP, score = NULL, feedback = NULL, checked_by = NULL, checked_at = NULL WHERE id = ?',
                         (file_path, existing['id']))
            flash('Работа пересдана!', 'success')
        else:
            conn.execute('INSERT INTO submissions (lab_work_id, student_id, file_path) VALUES (?, ?, ?)',
                         (lab_id, current_user.id, file_path))
            flash('Работа сдана!', 'success')
        
        conn.commit()
        conn.close()
        return redirect(url_for('student_dashboard'))
    
    conn.close()
    return render_template('student_submit.html', lab=lab, existing=existing)

if __name__ == '__main__':
    init_db()
    app.run(debug=True, host='0.0.0.0', port=5000)