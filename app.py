from flask import Flask, render_template, request, redirect, url_for, flash, session, send_from_directory
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from datetime import datetime
import os
import hashlib

app = Flask(__name__)
app.config['SECRET_KEY'] = 'a8f5e2c9b4d7a1e6f3c8b5d2a9e6f3c0b7d4a1e8f5c2b9d6a3e0f7c4b1d8a5e2'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///operational_plans.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024

if not os.path.exists(app.config['UPLOAD_FOLDER']):
    os.makedirs(app.config['UPLOAD_FOLDER'])

db = SQLAlchemy(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    full_name = db.Column(db.String(100), nullable=False)
    role = db.Column(db.String(20), nullable=False)
    department_id = db.Column(db.Integer, db.ForeignKey('department.id'), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    department = db.relationship('Department', backref='users')

class Department(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    description = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class OperationalPlan(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    department_id = db.Column(db.Integer, db.ForeignKey('department.id'), nullable=False)
    year = db.Column(db.Integer, nullable=False)
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    department = db.relationship('Department', backref='plans')
    creator = db.relationship('User', backref='created_plans')

class Goal(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    plan_id = db.Column(db.Integer, db.ForeignKey('operational_plan.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    plan = db.relationship('OperationalPlan', backref='goals')

class Activity(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    goal_id = db.Column(db.Integer, db.ForeignKey('goal.id'), nullable=False)
    status = db.Column(db.String(20), default='pending')
    completion_percentage = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    goal = db.relationship('Goal', backref='activities')

class Evidence(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    filename = db.Column(db.String(200), nullable=False)
    original_filename = db.Column(db.String(200), nullable=False)
    file_path = db.Column(db.String(300), nullable=False)
    activity_id = db.Column(db.Integer, db.ForeignKey('activity.id'), nullable=False)
    uploaded_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    uploaded_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    activity = db.relationship('Activity', backref='evidences')
    uploader = db.relationship('User', backref='uploaded_evidences')

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

@app.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return render_template('landing.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        user = User.query.filter_by(username=username).first()
        
        if user and check_password_hash(user.password, password):
            login_user(user)
            flash('تم تسجيل الدخول بنجاح', 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('اسم المستخدم أو كلمة المرور غير صحيحة', 'danger')
    
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('تم تسجيل الخروج بنجاح', 'success')
    return redirect(url_for('login'))

@app.route('/dashboard')
@login_required
def dashboard():
    if current_user.role == 'admin':
        users_count = User.query.count()
        departments_count = Department.query.count()
        plans_count = OperationalPlan.query.count()
        return render_template('admin_dashboard.html', 
                             users_count=users_count,
                             departments_count=departments_count,
                             plans_count=plans_count)
    elif current_user.role == 'dean':
        # عميد الكلية يرى كل الأقسام
        departments = Department.query.all()
        all_stats = []
        for dept in departments:
            plans = OperationalPlan.query.filter_by(department_id=dept.id).all()
            total_activities = 0
            completed_activities = 0
            for plan in plans:
                for goal in plan.goals:
                    total_activities += len(goal.activities)
                    completed_activities += sum(1 for activity in goal.activities if activity.status == 'completed')
            progress = (completed_activities / total_activities * 100) if total_activities > 0 else 0
            all_stats.append({
                'department': dept,
                'plans': plans,
                'progress': round(progress, 2),
                'total_activities': total_activities,
                'completed_activities': completed_activities
            })
        return render_template('dean_dashboard.html', all_stats=all_stats)
    else:
        if current_user.department_id:
            plans = OperationalPlan.query.filter_by(department_id=current_user.department_id).all()
            plan_progress = []
            for plan in plans:
                total_activities = 0
                completed_activities = 0
                for goal in plan.goals:
                    total_activities += len(goal.activities)
                    completed_activities += sum(1 for activity in goal.activities if activity.status == 'completed')
                
                progress = (completed_activities / total_activities * 100) if total_activities > 0 else 0
                plan_progress.append({
                    'plan': plan,
                    'progress': round(progress, 2),
                    'total_activities': total_activities,
                    'completed_activities': completed_activities
                })
            
            return render_template('department_dashboard.html', 
                                 plan_progress=plan_progress,
                                 department=current_user.department)
        else:
            flash('لم يتم تعيين قسم لحسابك', 'warning')
            return render_template('department_dashboard.html', plan_progress=[], department=None)

@app.route('/admin/users')
@login_required
def admin_users():
    if current_user.role != 'admin':
        flash('غير مصرح لك بالوصول إلى هذه الصفحة', 'danger')
        return redirect(url_for('dashboard'))
    
    users = User.query.all()
    departments = Department.query.all()
    return render_template('admin_users.html', users=users, departments=departments)

@app.route('/admin/users/add', methods=['POST'])
@login_required
def add_user():
    if current_user.role != 'admin':
        flash('غير مصرح لك بالوصول إلى هذه الصفحة', 'danger')
        return redirect(url_for('dashboard'))
    
    username = request.form.get('username')
    email = request.form.get('email')
    password = request.form.get('password')
    full_name = request.form.get('full_name')
    role = request.form.get('role')
    department_id = request.form.get('department_id')
    
    if User.query.filter_by(username=username).first():
        flash('اسم المستخدم موجود بالفعل', 'danger')
        return redirect(url_for('admin_users'))
    
    if User.query.filter_by(email=email).first():
        flash('البريد الإلكتروني موجود بالفعل', 'danger')
        return redirect(url_for('admin_users'))
    
    hashed_password = generate_password_hash(password, method='pbkdf2:sha256')
    new_user = User(
        username=username,
        email=email,
        password=hashed_password,
        full_name=full_name,
        role=role,
        department_id=int(department_id) if department_id else None
    )
    
    db.session.add(new_user)
    db.session.commit()
    
    flash('تم إضافة المستخدم بنجاح', 'success')
    return redirect(url_for('admin_users'))

@app.route('/admin/users/edit/<int:user_id>', methods=['POST'])
@login_required
def edit_user(user_id):
    if current_user.role != 'admin':
        flash('غير مصرح لك بالوصول إلى هذه الصفحة', 'danger')
        return redirect(url_for('dashboard'))
    
    user = User.query.get_or_404(user_id)
    
    user.username = request.form.get('username')
    user.email = request.form.get('email')
    user.full_name = request.form.get('full_name')
    user.role = request.form.get('role')
    department_id = request.form.get('department_id')
    user.department_id = int(department_id) if department_id else None
    
    password = request.form.get('password')
    if password:
        user.password = generate_password_hash(password, method='pbkdf2:sha256')
    
    db.session.commit()
    
    flash('تم تحديث المستخدم بنجاح', 'success')
    return redirect(url_for('admin_users'))

@app.route('/admin/users/delete/<int:user_id>', methods=['POST'])
@login_required
def delete_user(user_id):
    if current_user.role != 'admin':
        flash('غير مصرح لك بالوصول إلى هذه الصفحة', 'danger')
        return redirect(url_for('dashboard'))
    
    user = User.query.get_or_404(user_id)
    
    if user.id == current_user.id:
        flash('لا يمكنك حذف حسابك الخاص', 'danger')
        return redirect(url_for('admin_users'))
    
    db.session.delete(user)
    db.session.commit()
    
    flash('تم حذف المستخدم بنجاح', 'success')
    return redirect(url_for('admin_users'))

@app.route('/admin/departments')
@login_required
def admin_departments():
    if current_user.role != 'admin':
        flash('غير مصرح لك بالوصول إلى هذه الصفحة', 'danger')
        return redirect(url_for('dashboard'))
    
    departments = Department.query.all()
    return render_template('admin_departments.html', departments=departments)

@app.route('/admin/departments/add', methods=['POST'])
@login_required
def add_department():
    if current_user.role != 'admin':
        flash('غير مصرح لك بالوصول إلى هذه الصفحة', 'danger')
        return redirect(url_for('dashboard'))
    
    name = request.form.get('name')
    description = request.form.get('description')
    
    if Department.query.filter_by(name=name).first():
        flash('القسم موجود بالفعل', 'danger')
        return redirect(url_for('admin_departments'))
    
    new_department = Department(name=name, description=description)
    db.session.add(new_department)
    db.session.commit()
    
    flash('تم إضافة القسم بنجاح', 'success')
    return redirect(url_for('admin_departments'))

@app.route('/admin/departments/delete/<int:dept_id>', methods=['POST'])
@login_required
def delete_department(dept_id):
    if current_user.role != 'admin':
        flash('غير مصرح لك بالوصول إلى هذه الصفحة', 'danger')
        return redirect(url_for('dashboard'))
    
    department = Department.query.get_or_404(dept_id)
    db.session.delete(department)
    db.session.commit()
    
    flash('تم حذف القسم بنجاح', 'success')
    return redirect(url_for('admin_departments'))

@app.route('/plans')
@login_required
def plans():
    if current_user.role == 'admin':
        all_plans = OperationalPlan.query.all()
        departments = Department.query.all()
    elif current_user.role == 'dean':
        # عميد الكلية يرى كل الخطط (للقراءة فقط)
        all_plans = OperationalPlan.query.all()
        departments = []
    else:
        # رئيس القسم وأعضاء التدريس يرون خطط قسمهم فقط
        all_plans = OperationalPlan.query.filter_by(department_id=current_user.department_id).all()
        departments = []
    
    return render_template('plans.html', plans=all_plans, departments=departments)

@app.route('/plans/add', methods=['POST'])
@login_required
def add_plan():
    # فقط رئيس القسم يمكنه إضافة خطط تشغيلية
    if current_user.role != 'department_head':
        flash('فقط رئيس القسم يمكنه إضافة خطط تشغيلية', 'danger')
        return redirect(url_for('plans'))
    
    name = request.form.get('name')
    year = request.form.get('year')
    department_id = current_user.department_id
    
    new_plan = OperationalPlan(
        name=name,
        year=int(year),
        department_id=int(department_id),
        created_by=current_user.id
    )
    
    db.session.add(new_plan)
    db.session.commit()
    
    flash('تم إضافة الخطة التشغيلية بنجاح', 'success')
    return redirect(url_for('plans'))

@app.route('/plans/<int:plan_id>')
@login_required
def view_plan(plan_id):
    plan = OperationalPlan.query.get_or_404(plan_id)
    
    # الأدمن وعميد الكلية يرون كل الخطط، الباقي يرون قسمهم فقط
    if current_user.role not in ['admin', 'dean'] and current_user.department_id != plan.department_id:
        flash('غير مصرح لك بالوصول إلى هذه الخطة', 'danger')
        return redirect(url_for('plans'))
    
    total_activities = 0
    completed_activities = 0
    
    for goal in plan.goals:
        total_activities += len(goal.activities)
        completed_activities += sum(1 for activity in goal.activities if activity.status == 'completed')
    
    progress = (completed_activities / total_activities * 100) if total_activities > 0 else 0
    
    return render_template('view_plan.html', 
                         plan=plan, 
                         progress=round(progress, 2),
                         total_activities=total_activities,
                         completed_activities=completed_activities)

@app.route('/plans/<int:plan_id>/goals/add', methods=['POST'])
@login_required
def add_goal(plan_id):
    plan = OperationalPlan.query.get_or_404(plan_id)
    
    if current_user.role not in ['admin', 'department_head']:
        flash('غير مصرح لك بإضافة أهداف', 'danger')
        return redirect(url_for('view_plan', plan_id=plan_id))
    
    if current_user.role == 'department_head' and current_user.department_id != plan.department_id:
        flash('غير مصرح لك بإضافة أهداف لهذه الخطة', 'danger')
        return redirect(url_for('view_plan', plan_id=plan_id))
    
    title = request.form.get('title')
    description = request.form.get('description')
    
    new_goal = Goal(
        title=title,
        description=description,
        plan_id=plan_id
    )
    
    db.session.add(new_goal)
    db.session.commit()
    
    flash('تم إضافة الهدف بنجاح', 'success')
    return redirect(url_for('view_plan', plan_id=plan_id))

@app.route('/goals/<int:goal_id>/edit', methods=['POST'])
@login_required
def edit_goal(goal_id):
    goal = Goal.query.get_or_404(goal_id)
    
    # فقط رئيس القسم (في قسمه) والأدمن يمكنهم تعديل الأهداف
    if current_user.role == 'admin':
        pass
    elif current_user.role == 'department_head' and current_user.department_id == goal.plan.department_id:
        pass
    else:
        flash('غير مصرح لك بتعديل الأهداف', 'danger')
        return redirect(url_for('view_plan', plan_id=goal.plan_id))
    
    goal.title = request.form.get('title')
    goal.description = request.form.get('description')
    
    db.session.commit()
    
    flash('تم تحديث الهدف بنجاح', 'success')
    return redirect(url_for('view_plan', plan_id=goal.plan_id))

@app.route('/goals/<int:goal_id>/delete', methods=['POST'])
@login_required
def delete_goal(goal_id):
    goal = Goal.query.get_or_404(goal_id)
    plan_id = goal.plan_id
    
    # فقط رئيس القسم (في قسمه) والأدمن يمكنهم حذف أهداف
    if current_user.role == 'admin':
        pass
    elif current_user.role == 'department_head' and current_user.department_id == goal.plan.department_id:
        pass
    else:
        flash('غير مصرح لك بحذف الأهداف', 'danger')
        return redirect(url_for('view_plan', plan_id=plan_id))
    
    db.session.delete(goal)
    db.session.commit()
    
    flash('تم حذف الهدف بنجاح', 'success')
    return redirect(url_for('view_plan', plan_id=plan_id))

@app.route('/goals/<int:goal_id>/activities/add', methods=['POST'])
@login_required
def add_activity(goal_id):
    goal = Goal.query.get_or_404(goal_id)
    
    # فقط رئيس القسم (في قسمه) والأدمن يمكنهم إضافة أنشطة
    if current_user.role == 'admin':
        pass  # الأدمن مسموح له
    elif current_user.role == 'department_head' and current_user.department_id == goal.plan.department_id:
        pass  # رئيس القسم في قسمه فقط
    else:
        flash('غير مصرح لك بإضافة أنشطة', 'danger')
        return redirect(url_for('view_plan', plan_id=goal.plan_id))
    
    title = request.form.get('title')
    description = request.form.get('description')
    
    new_activity = Activity(
        title=title,
        description=description,
        goal_id=goal_id
    )
    
    db.session.add(new_activity)
    db.session.commit()
    
    flash('تم إضافة النشاط بنجاح', 'success')
    return redirect(url_for('view_plan', plan_id=goal.plan_id))

@app.route('/activities/<int:activity_id>/edit', methods=['POST'])
@login_required
def edit_activity(activity_id):
    activity = Activity.query.get_or_404(activity_id)
    
    # فقط رئيس القسم (في قسمه) والأدمن يمكنهم تعديل الأنشطة
    if current_user.role == 'admin':
        pass
    elif current_user.role == 'department_head' and current_user.department_id == activity.goal.plan.department_id:
        pass
    else:
        flash('غير مصرح لك بتعديل الأنشطة', 'danger')
        return redirect(url_for('view_plan', plan_id=activity.goal.plan_id))
    
    activity.title = request.form.get('title')
    activity.description = request.form.get('description')
    activity.status = request.form.get('status')
    
    db.session.commit()
    
    flash('تم تحديث النشاط بنجاح', 'success')
    return redirect(url_for('view_plan', plan_id=activity.goal.plan_id))

@app.route('/activities/<int:activity_id>/delete', methods=['POST'])
@login_required
def delete_activity(activity_id):
    activity = Activity.query.get_or_404(activity_id)
    plan_id = activity.goal.plan_id
    
    # فقط رئيس القسم (في قسمه) والأدمن يمكنهم حذف أنشطة
    if current_user.role == 'admin':
        pass
    elif current_user.role == 'department_head' and current_user.department_id == activity.goal.plan.department_id:
        pass
    else:
        flash('غير مصرح لك بحذف الأنشطة', 'danger')
        return redirect(url_for('view_plan', plan_id=plan_id))
    
    db.session.delete(activity)
    db.session.commit()
    
    flash('تم حذف النشاط بنجاح', 'success')
    return redirect(url_for('view_plan', plan_id=plan_id))

@app.route('/activities/<int:activity_id>/evidence/upload', methods=['POST'])
@login_required
def upload_evidence(activity_id):
    activity = Activity.query.get_or_404(activity_id)
    
    # التحقق من أن المستخدم ينتمي لنفس القسم أو أدمن
    if current_user.role not in ['admin', 'dean'] and current_user.department_id != activity.goal.plan.department_id:
        flash('غير مصرح لك برفع أدلة لهذا النشاط', 'danger')
        return redirect(url_for('view_plan', plan_id=activity.goal.plan_id))
    
    # عميد الكلية للقراءة فقط
    if current_user.role == 'dean':
        flash('عميد الكلية للاطلاع فقط', 'danger')
        return redirect(url_for('view_plan', plan_id=activity.goal.plan_id))
    
    if 'evidence_file' not in request.files:
        flash('لم يتم اختيار ملف', 'danger')
        return redirect(url_for('view_plan', plan_id=activity.goal.plan_id))
    
    file = request.files['evidence_file']
    
    if file.filename == '':
        flash('لم يتم اختيار ملف', 'danger')
        return redirect(url_for('view_plan', plan_id=activity.goal.plan_id))
    
    if file:
        original_filename = secure_filename(file.filename)
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f"{timestamp}_{original_filename}"
        file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(file_path)
        
        new_evidence = Evidence(
            filename=filename,
            original_filename=original_filename,
            file_path=file_path,
            activity_id=activity_id,
            uploaded_by=current_user.id
        )
        
        db.session.add(new_evidence)
        db.session.commit()
        
        flash('تم رفع الدليل بنجاح', 'success')
    
    return redirect(url_for('view_plan', plan_id=activity.goal.plan_id))

@app.route('/evidence/<int:evidence_id>/delete', methods=['POST'])
@login_required
def delete_evidence(evidence_id):
    evidence = Evidence.query.get_or_404(evidence_id)
    plan_id = evidence.activity.goal.plan_id
    
    # الأدمن أو رئيس القسم (في قسمه) أو صاحب الدليل يمكنهم الحذف
    can_delete = False
    if current_user.role == 'admin':
        can_delete = True
    elif current_user.role == 'department_head' and current_user.department_id == evidence.activity.goal.plan.department_id:
        can_delete = True
    elif evidence.uploaded_by == current_user.id:
        can_delete = True
    
    if not can_delete:
        flash('غير مصرح لك بحذف هذا الدليل', 'danger')
        return redirect(url_for('view_plan', plan_id=plan_id))
    
    if os.path.exists(evidence.file_path):
        os.remove(evidence.file_path)
    
    db.session.delete(evidence)
    db.session.commit()
    
    flash('تم حذف الدليل بنجاح', 'success')
    return redirect(url_for('view_plan', plan_id=plan_id))

@app.route('/uploads/<filename>')
@login_required
def download_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

@app.route('/reports')
@login_required
def reports():
    # الأدمن وعميد الكلية فقط يمكنهم رؤية التقارير الشاملة
    if current_user.role in ['admin', 'dean']:
        departments = Department.query.all()
        all_plans_data = []
        
        for dept in departments:
            plans = OperationalPlan.query.filter_by(department_id=dept.id).all()
            for plan in plans:
                plan_data = {
                    'plan': plan,
                    'department': dept,
                    'goals': []
                }
                total_activities = 0
                completed_activities = 0
                
                for goal in plan.goals:
                    goal_data = {
                        'goal': goal,
                        'activities': goal.activities,
                        'total': len(goal.activities),
                        'completed': sum(1 for a in goal.activities if a.status == 'completed')
                    }
                    total_activities += goal_data['total']
                    completed_activities += goal_data['completed']
                    plan_data['goals'].append(goal_data)
                
                plan_data['total_activities'] = total_activities
                plan_data['completed_activities'] = completed_activities
                plan_data['progress'] = round((completed_activities / total_activities * 100) if total_activities > 0 else 0, 2)
                all_plans_data.append(plan_data)
        
        return render_template('reports.html', all_plans_data=all_plans_data)
    elif current_user.role == 'department_head' and current_user.department_id:
        # رئيس القسم يرى تقارير قسمه فقط
        dept = current_user.department
        plans = OperationalPlan.query.filter_by(department_id=dept.id).all()
        all_plans_data = []
        
        for plan in plans:
            plan_data = {
                'plan': plan,
                'department': dept,
                'goals': []
            }
            total_activities = 0
            completed_activities = 0
            
            for goal in plan.goals:
                goal_data = {
                    'goal': goal,
                    'activities': goal.activities,
                    'total': len(goal.activities),
                    'completed': sum(1 for a in goal.activities if a.status == 'completed')
                }
                total_activities += goal_data['total']
                completed_activities += goal_data['completed']
                plan_data['goals'].append(goal_data)
            
            plan_data['total_activities'] = total_activities
            plan_data['completed_activities'] = completed_activities
            plan_data['progress'] = round((completed_activities / total_activities * 100) if total_activities > 0 else 0, 2)
            all_plans_data.append(plan_data)
        
        return render_template('reports.html', all_plans_data=all_plans_data)
    else:
        return redirect(url_for('dashboard'))

@app.route('/profile')
@login_required
def profile():
    if current_user.role == 'admin':
        stats = {
            'users_count': User.query.count(),
            'departments_count': Department.query.count(),
            'plans_count': OperationalPlan.query.count()
        }
    else:
        uploaded_files = Evidence.query.filter_by(uploaded_by=current_user.id).count()
        department_plans = OperationalPlan.query.filter_by(department_id=current_user.department_id).count() if current_user.department_id else 0
        stats = {
            'uploaded_files': uploaded_files,
            'department_plans': department_plans
        }
    
    return render_template('profile.html', stats=stats)

@app.route('/profile/update', methods=['POST'])
@login_required
def update_profile():
    full_name = request.form.get('full_name')
    email = request.form.get('email')
    current_password = request.form.get('current_password')
    new_password = request.form.get('new_password')
    confirm_password = request.form.get('confirm_password')
    
    if email != current_user.email:
        existing_user = User.query.filter_by(email=email).first()
        if existing_user:
            flash('البريد الإلكتروني مستخدم بالفعل', 'danger')
            return redirect(url_for('profile'))
    
    current_user.full_name = full_name
    current_user.email = email
    
    if new_password:
        if not current_password:
            flash('يجب إدخال كلمة المرور الحالية لتغيير كلمة المرور', 'danger')
            return redirect(url_for('profile'))
        
        if not check_password_hash(current_user.password, current_password):
            flash('كلمة المرور الحالية غير صحيحة', 'danger')
            return redirect(url_for('profile'))
        
        if new_password != confirm_password:
            flash('كلمة المرور الجديدة وتأكيدها غير متطابقين', 'danger')
            return redirect(url_for('profile'))
        
        current_user.password = generate_password_hash(new_password, method='pbkdf2:sha256')
    
    db.session.commit()
    flash('تم تحديث الملف الشخصي بنجاح', 'success')
    return redirect(url_for('profile'))

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        
        if not User.query.filter_by(username='admin').first():
            admin_user = User(
                username='admin',
                email='admin@example.com',
                password=generate_password_hash('admin123', method='pbkdf2:sha256'),
                full_name='المسؤول',
                role='admin'
            )
            db.session.add(admin_user)
            db.session.commit()
            print("Admin user created: username='admin', password='admin123'")
    
    app.run(debug=True)
