from flask import Flask, render_template, request, jsonify, redirect, url_for, flash
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from models import db, User, Courier, Order, OrderStatus, CourierStatus, UserRole
from datetime import datetime, timedelta
from sqlalchemy import func, text
import random
import string

app = Flask(__name__)

# Конфигурация
app.config['SECRET_KEY'] = 'your-secret-key-change-this'
app.config['SQLALCHEMY_DATABASE_URI'] = 'postgresql://postgres:postgres@localhost:5432/logistics_db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {
    'pool_size': 10,
    'pool_recycle': 3600,
    'pool_pre_ping': True,
}

db.init_app(app)

# Настройка Flask-Login
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'
login_manager.login_message = 'Пожалуйста, авторизуйтесь для доступа к этой странице'

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

def generate_order_number():
    """Генерация уникального номера заказа"""
    prefix = 'ORD'
    timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
    random_str = ''.join(random.choices(string.digits, k=4))
    return f"{prefix}-{timestamp}-{random_str}"

def find_best_courier(order):
    """Алгоритм распределения заказа по курьеру"""
    available_couriers = Courier.query.filter(
        Courier.status == CourierStatus.AVAILABLE.value,
        Courier.current_load < Courier.max_load
    ).all()
    
    if not available_couriers:
        return None
    
    vehicle_score = {
        'car': 3,
        'bike': 2,
        'foot': 1
    }
    
    scored_couriers = []
    for courier in available_couriers:
        load_score = (courier.max_load - courier.current_load) / courier.max_load
        vehicle_score_value = vehicle_score.get(courier.vehicle_type, 1)
        
        if order.priority >= 2:
            total_score = load_score * 0.4 + vehicle_score_value * 0.6
        else:
            total_score = load_score * 0.7 + vehicle_score_value * 0.3
        
        scored_couriers.append((total_score, courier))
    
    scored_couriers.sort(key=lambda x: x[0], reverse=True)
    return scored_couriers[0][1]

def auto_assign_order(order):
    """Автоматическое назначение заказа"""
    best_courier = find_best_courier(order)
    
    if best_courier:
        order.courier_id = best_courier.id
        order.status = OrderStatus.ASSIGNED.value
        order.assigned_at = datetime.utcnow()
        best_courier.current_load += 1
        best_courier.status = CourierStatus.BUSY.value
        db.session.commit()
        return True
    return False

def update_courier_load_and_status(courier_id):
    """Обновление загрузки и статуса курьера на основе активных заказов"""
    courier = Courier.query.get(courier_id)
    if not courier:
        return
    
    # Подсчитываем реальное количество активных заказов
    active_orders_count = Order.query.filter(
        Order.courier_id == courier_id,
        Order.status.in_([OrderStatus.ASSIGNED.value, OrderStatus.PICKED_UP.value, OrderStatus.DELIVERING.value])
    ).count()
    
    # Обновляем текущую загрузку
    courier.current_load = active_orders_count
    
    # Обновляем статус
    if active_orders_count == 0:
        courier.status = CourierStatus.AVAILABLE.value
    else:
        courier.status = CourierStatus.BUSY.value
    
    db.session.commit()
    return courier

def get_status_rus(status):
    """Перевод статуса на русский"""
    status_map = {
        'pending': 'Ожидает назначения',
        'assigned': 'Назначен',
        'picked_up': 'Забран у клиента',
        'delivering': 'В доставке',
        'delivered': 'Доставлен',
        'cancelled': 'Отменен'
    }
    return status_map.get(status, status)

# Создание таблиц и тестовых данных
with app.app_context():
    db.create_all()
    print("✅ Таблицы успешно созданы в PostgreSQL")
    
    # Создание тестового админа
    if not User.query.filter_by(username='admin').first():
        admin = User(username='admin', role=UserRole.ADMIN.value)
        admin.set_password('admin123')
        db.session.add(admin)
        print("✅ Создан администратор: admin / admin123")
    
    # Создание курьеров и их учетных записей
    couriers_data = [
        {'name': 'Иван Петров', 'phone': '+7-999-123-4567', 'vehicle_type': 'car', 'username': 'ivan', 'password': 'ivan123'},
        {'name': 'Мария Сидорова', 'phone': '+7-999-234-5678', 'vehicle_type': 'bike', 'username': 'maria', 'password': 'maria123'},
        {'name': 'Алексей Смирнов', 'phone': '+7-999-345-6789', 'vehicle_type': 'car', 'username': 'alexey', 'password': 'alexey123'},
    ]
    
    for courier_data in couriers_data:
        if not User.query.filter_by(username=courier_data['username']).first():
            courier = Courier(
                name=courier_data['name'],
                phone=courier_data['phone'],
                vehicle_type=courier_data['vehicle_type']
            )
            db.session.add(courier)
            db.session.flush()
            
            user = User(
                username=courier_data['username'],
                role=UserRole.COURIER.value,
                courier_id=courier.id
            )
            user.set_password(courier_data['password'])
            db.session.add(user)
            print(f"✅ Создан курьер: {courier_data['username']} / {courier_data['password']}")
    
    db.session.commit()
    
    # Добавление тестовых заказов
    if Order.query.count() == 0:
        print("📦 Добавление тестовых заказов...")
        test_orders = [
            Order(
                order_number=generate_order_number(),
                customer_name="ООО 'Ромашка'",
                customer_address="ул. Ленина, 10",
                customer_phone="+7-495-123-4567",
                delivery_address="ул. Пушкина, 25",
                priority=2,
                estimated_time=45
            ),
            Order(
                order_number=generate_order_number(),
                customer_name="ИП Иванов",
                customer_address="пр. Мира, 5",
                customer_phone="+7-495-234-5678",
                delivery_address="ул. Гагарина, 15",
                priority=1,
                estimated_time=30
            ),
            Order(
                order_number=generate_order_number(),
                customer_name="ЗАО 'Весна'",
                customer_address="ул. Советская, 20",
                customer_phone="+7-495-345-6789",
                delivery_address="ул. Лермонтова, 8",
                priority=3,
                estimated_time=60
            ),
        ]
        db.session.add_all(test_orders)
        db.session.commit()
        print(f"✅ Добавлено {len(test_orders)} тестовых заказов")

@app.route('/login', methods=['GET', 'POST'])
def login():
    """Страница авторизации"""
    if current_user.is_authenticated:
        if current_user.is_admin():
            return redirect(url_for('admin_dashboard'))
        else:
            return redirect(url_for('courier_dashboard'))
    
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        user = User.query.filter_by(username=username).first()
        
        if user and user.check_password(password):
            login_user(user)
            flash(f'Добро пожаловать, {username}!', 'success')
            
            if user.is_admin():
                return redirect(url_for('admin_dashboard'))
            else:
                return redirect(url_for('courier_dashboard'))
        else:
            flash('Неверное имя пользователя или пароль', 'danger')
    
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    """Выход из системы"""
    logout_user()
    flash('Вы вышли из системы', 'info')
    return redirect(url_for('login'))

@app.route('/')
def index():
    """Перенаправление на соответствующую панель"""
    if current_user.is_authenticated:
        if current_user.is_admin():
            return redirect(url_for('admin_dashboard'))
        else:
            return redirect(url_for('courier_dashboard'))
    return redirect(url_for('login'))

# ==================== АДМИН ПАНЕЛЬ ====================

@app.route('/admin')
@login_required
def admin_dashboard():
    """Админ панель - полная статистика и управление"""
    if not current_user.is_admin():
        flash('Доступ запрещен', 'danger')
        return redirect(url_for('courier_dashboard'))
    
    total_orders = Order.query.count()
    pending_orders = Order.query.filter_by(status=OrderStatus.PENDING.value).count()
    delivering_orders = Order.query.filter(
        Order.status.in_([OrderStatus.ASSIGNED.value, OrderStatus.PICKED_UP.value, OrderStatus.DELIVERING.value])
    ).count()
    
    today_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    delivered_today = Order.query.filter(
        Order.status == OrderStatus.DELIVERED.value,
        Order.delivered_at >= today_start
    ).count()
    
    # Обновляем статусы всех курьеров
    for courier in Courier.query.all():
        update_courier_load_and_status(courier.id)
    
    active_couriers = Courier.query.filter_by(status=CourierStatus.AVAILABLE.value).count()
    total_couriers = Courier.query.count()
    
    recent_orders = Order.query.order_by(Order.created_at.desc()).limit(10).all()
    
    critical_orders = []
    pending_orders_list = Order.query.filter_by(status=OrderStatus.PENDING.value).all()
    for order in pending_orders_list:
        wait_time = order.get_time_in_status()
        if wait_time > timedelta(minutes=30):
            critical_orders.append(order)
    
    stats = {
        'total_orders': total_orders,
        'pending_orders': pending_orders,
        'delivering_orders': delivering_orders,
        'delivered_today': delivered_today,
        'active_couriers': active_couriers,
        'total_couriers': total_couriers,
        'critical_orders': len(critical_orders)
    }
    
    return render_template('admin_dashboard.html', stats=stats, recent_orders=recent_orders, critical_orders=critical_orders, get_status_rus=get_status_rus)

@app.route('/admin/orders')
@login_required
def admin_orders():
    """Управление заказами (админ)"""
    if not current_user.is_admin():
        flash('Доступ запрещен', 'danger')
        return redirect(url_for('courier_dashboard'))
    
    status_filter = request.args.get('status', 'all')
    
    query = Order.query
    if status_filter != 'all':
        query = query.filter_by(status=status_filter)
    
    orders_list = query.order_by(Order.priority.desc(), Order.created_at.desc()).all()
    return render_template('admin_orders.html', orders=orders_list, current_filter=status_filter, get_status_rus=get_status_rus)

@app.route('/admin/order/create', methods=['GET', 'POST'])
@login_required
def admin_create_order():
    """Создание заказа (админ)"""
    if not current_user.is_admin():
        flash('Доступ запрещен', 'danger')
        return redirect(url_for('courier_dashboard'))
    
    if request.method == 'POST':
        order = Order(
            order_number=generate_order_number(),
            customer_name=request.form['customer_name'],
            customer_address=request.form['customer_address'],
            customer_phone=request.form['customer_phone'],
            delivery_address=request.form['delivery_address'],
            priority=int(request.form.get('priority', 1)),
            estimated_time=int(request.form.get('estimated_time', 30))
        )
        db.session.add(order)
        db.session.commit()
        
        auto_assign_order(order)
        
        flash('Заказ успешно создан!', 'success')
        return redirect(url_for('admin_orders'))
    
    return render_template('order_form.html')

@app.route('/admin/order/<int:order_id>/delete', methods=['POST'])
@login_required
def admin_delete_order(order_id):
    """Удаление заказа (админ)"""
    if not current_user.is_admin():
        return jsonify({'success': False, 'error': 'Доступ запрещен'})
    
    order = Order.query.get_or_404(order_id)
    
    # Если заказ назначен курьеру, обновляем его загрузку
    if order.courier_id and order.status not in [OrderStatus.DELIVERED.value, OrderStatus.CANCELLED.value]:
        update_courier_load_and_status(order.courier_id)
    
    db.session.delete(order)
    db.session.commit()
    
    flash('Заказ успешно удален', 'success')
    return jsonify({'success': True})

@app.route('/admin/couriers')
@login_required
def admin_couriers():
    """Управление курьерами (админ)"""
    if not current_user.is_admin():
        flash('Доступ запрещен', 'danger')
        return redirect(url_for('courier_dashboard'))
    
    # Обновляем загрузку всех курьеров перед отображением
    for courier in Courier.query.all():
        update_courier_load_and_status(courier.id)
    
    couriers_list = Courier.query.all()
    return render_template('admin_couriers.html', couriers=couriers_list, get_status_rus=get_status_rus)

@app.route('/admin/courier/create', methods=['POST'])
@login_required
def admin_create_courier():
    """Создание курьера (админ)"""
    if not current_user.is_admin():
        return jsonify({'success': False, 'error': 'Доступ запрещен'})
    
    courier = Courier(
        name=request.form['name'],
        phone=request.form['phone'],
        vehicle_type=request.form['vehicle_type']
    )
    db.session.add(courier)
    db.session.flush()
    
    username = request.form.get('username', request.form['name'].lower().replace(' ', '_'))
    password = request.form.get('password', 'password123')
    
    user = User(
        username=username,
        role=UserRole.COURIER.value,
        courier_id=courier.id
    )
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    
    flash(f'Курьер добавлен! Логин: {username}, Пароль: {password}', 'success')
    return redirect(url_for('admin_couriers'))

@app.route('/admin/courier/<int:courier_id>/delete', methods=['POST'])
@login_required
def admin_delete_courier(courier_id):
    """Удаление курьера (админ)"""
    if not current_user.is_admin():
        return jsonify({'success': False, 'error': 'Доступ запрещен'})
    
    courier = Courier.query.get_or_404(courier_id)
    
    # Проверяем, есть ли у курьера активные заказы
    active_orders = Order.query.filter(
        Order.courier_id == courier_id,
        Order.status.in_([OrderStatus.ASSIGNED.value, OrderStatus.PICKED_UP.value, OrderStatus.DELIVERING.value])
    ).count()
    
    if active_orders > 0:
        flash('Нельзя удалить курьера с активными заказами', 'danger')
        return jsonify({'success': False, 'error': 'У курьера есть активные заказы'})
    
    # Удаляем связанного пользователя
    if courier.user:
        db.session.delete(courier.user)
    
    # Переназначаем завершенные заказы (убираем связь с курьером)
    Order.query.filter_by(courier_id=courier_id).update({Order.courier_id: None})
    
    db.session.delete(courier)
    db.session.commit()
    
    flash('Курьер успешно удален', 'success')
    return jsonify({'success': True})

# ==================== ОБЩИЙ МАРШРУТ ДЛЯ СТАТУСОВ КУРЬЕРОВ ====================

@app.route('/api/courier/update-status', methods=['POST'])
@login_required
def api_update_courier_status():
    """Универсальное обновление статуса курьера (и для админа, и для курьера)"""
    data = request.json
    courier_id = data.get('courier_id')
    new_status = data.get('status')
    
    # Проверка прав
    if current_user.is_courier():
        # Курьер может менять только свой статус
        if courier_id != current_user.courier_id:
            return jsonify({'success': False, 'error': 'Вы можете менять только свой статус'})
    elif not current_user.is_admin():
        return jsonify({'success': False, 'error': 'Доступ запрещен'})
    
    courier = Courier.query.get_or_404(courier_id)
    
    # Проверка возможности смены статуса
    if new_status == CourierStatus.AVAILABLE.value:
        active_orders = Order.query.filter(
            Order.courier_id == courier_id,
            Order.status.in_([OrderStatus.ASSIGNED.value, OrderStatus.PICKED_UP.value, OrderStatus.DELIVERING.value])
        ).count()
        if active_orders > 0:
            return jsonify({'success': False, 'error': 'Нельзя стать доступным - есть активные заказы'})
    
    courier.status = new_status
    db.session.commit()
    
    # Обновляем загрузку
    update_courier_load_and_status(courier_id)
    
    return jsonify({
        'success': True, 
        'new_status': courier.status,
        'current_load': courier.current_load
    })

# ==================== КУРЬЕР ПАНЕЛЬ ====================

@app.route('/courier')
@login_required
def courier_dashboard():
    """Панель курьера - только свои заказы"""
    if not current_user.is_courier():
        flash('Доступ запрещен', 'danger')
        return redirect(url_for('admin_dashboard'))
    
    # Обновляем загрузку и статус текущего курьера
    update_courier_load_and_status(current_user.courier_id)
    
    my_orders = Order.query.filter_by(courier_id=current_user.courier_id).order_by(Order.created_at.desc()).all()
    
    # Доступные заказы для самовыбора (ожидающие назначения)
    available_orders = Order.query.filter_by(status=OrderStatus.PENDING.value).order_by(Order.priority.desc(), Order.created_at.asc()).all()
    
    stats = {
        'total_orders': len(my_orders),
        'completed_today': Order.query.filter(
            Order.courier_id == current_user.courier_id,
            Order.status == OrderStatus.DELIVERED.value,
            Order.delivered_at >= datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        ).count(),
        'active_orders': Order.query.filter(
            Order.courier_id == current_user.courier_id,
            Order.status.in_([OrderStatus.ASSIGNED.value, OrderStatus.PICKED_UP.value, OrderStatus.DELIVERING.value])
        ).count(),
    }
    
    courier_info = Courier.query.get(current_user.courier_id)
    
    return render_template('courier_dashboard.html', orders=my_orders, available_orders=available_orders, stats=stats, courier=courier_info, get_status_rus=get_status_rus)

@app.route('/courier/take-order/<int:order_id>', methods=['POST'])
@login_required
def courier_take_order(order_id):
    """Курьер берет заказ сам"""
    if not current_user.is_courier():
        return jsonify({'success': False, 'error': 'Доступ запрещен'})
    
    order = Order.query.get_or_404(order_id)
    courier = Courier.query.get(current_user.courier_id)
    
    # Проверяем, что заказ еще не назначен
    if order.status != OrderStatus.PENDING.value:
        return jsonify({'success': False, 'error': 'Заказ уже назначен другому курьеру'})
    
    # Проверяем, есть ли у курьера свободное место
    if courier.current_load >= courier.max_load:
        return jsonify({'success': False, 'error': 'У вас максимальная загрузка'})
    
    # Назначаем заказ курьеру
    order.courier_id = courier.id
    order.status = OrderStatus.ASSIGNED.value
    order.assigned_at = datetime.utcnow()
    
    db.session.commit()
    
    # Обновляем загрузку и статус курьера
    update_courier_load_and_status(courier.id)
    
    flash('Заказ успешно взят в работу!', 'success')
    return jsonify({'success': True})

@app.route('/courier/order/<int:order_id>/update-status', methods=['POST'])
@login_required
def courier_update_status(order_id):
    """Курьер обновляет статус заказа"""
    if not current_user.is_courier():
        return jsonify({'success': False, 'error': 'Доступ запрещен'})
    
    order = Order.query.get_or_404(order_id)
    
    if order.courier_id != current_user.courier_id:
        return jsonify({'success': False, 'error': 'Этот заказ не принадлежит вам'})
    
    new_status = request.json.get('status')
    old_status = order.status
    
    allowed_transitions = {
        OrderStatus.ASSIGNED.value: [OrderStatus.PICKED_UP.value, OrderStatus.CANCELLED.value],
        OrderStatus.PICKED_UP.value: [OrderStatus.DELIVERING.value, OrderStatus.CANCELLED.value],
        OrderStatus.DELIVERING.value: [OrderStatus.DELIVERED.value, OrderStatus.CANCELLED.value]
    }
    
    if new_status not in allowed_transitions.get(old_status, []):
        return jsonify({'success': False, 'error': 'Недопустимый переход статуса'})
    
    # Обновляем время в зависимости от статуса
    if new_status == OrderStatus.PICKED_UP.value:
        order.picked_up_at = datetime.utcnow()
        order.status = new_status
    elif new_status == OrderStatus.DELIVERED.value:
        order.delivered_at = datetime.utcnow()
        order.status = new_status
        # Рассчитываем фактическое время доставки
        if order.assigned_at:
            order.actual_time = int((order.delivered_at - order.assigned_at).total_seconds() / 60)
    elif new_status == OrderStatus.CANCELLED.value:
        order.status = new_status
    else:
        order.status = new_status
    
    db.session.commit()
    
    # Обновляем загрузку и статус курьера
    update_courier_load_and_status(current_user.courier_id)
    
    return jsonify({'success': True, 'new_status': order.status})

# ==================== ОБЩИЕ API ====================

@app.route('/order/<int:order_id>/status', methods=['POST'])
@login_required
def update_order_status(order_id):
    """Обновление статуса заказа (админ)"""
    if not current_user.is_admin():
        return jsonify({'success': False, 'error': 'Доступ запрещен'})
    
    order = Order.query.get_or_404(order_id)
    new_status = request.json.get('status')
    old_status = order.status
    old_courier_id = order.courier_id
    
    # Обновляем время в зависимости от статуса
    if new_status == OrderStatus.PICKED_UP.value and old_status == OrderStatus.ASSIGNED.value:
        order.picked_up_at = datetime.utcnow()
        order.status = new_status
    elif new_status == OrderStatus.DELIVERED.value and old_status in [OrderStatus.PICKED_UP.value, OrderStatus.DELIVERING.value]:
        order.delivered_at = datetime.utcnow()
        order.status = new_status
        if order.assigned_at:
            order.actual_time = int((order.delivered_at - order.assigned_at).total_seconds() / 60)
    elif new_status == OrderStatus.CANCELLED.value:
        order.status = new_status
    else:
        order.status = new_status
    
    db.session.commit()
    
    # Обновляем загрузку и статус курьера, если заказ был назначен
    if old_courier_id:
        update_courier_load_and_status(old_courier_id)
    
    return jsonify({'success': True, 'new_status': order.status})

@app.route('/order/<int:order_id>/assign', methods=['POST'])
@login_required
def manual_assign_order(order_id):
    """Ручное назначение заказа курьеру (админ)"""
    if not current_user.is_admin():
        return jsonify({'success': False, 'error': 'Доступ запрещен'})
    
    order = Order.query.get_or_404(order_id)
    courier_id = request.json.get('courier_id')
    
    courier = Courier.query.get(courier_id)
    if courier and courier.status == CourierStatus.AVAILABLE.value and courier.current_load < courier.max_load:
        order.courier_id = courier_id
        order.status = OrderStatus.ASSIGNED.value
        order.assigned_at = datetime.utcnow()
        db.session.commit()
        
        # Обновляем загрузку и статус курьера
        update_courier_load_and_status(courier_id)
        
        return jsonify({'success': True})
    
    return jsonify({'success': False, 'error': 'Курьер недоступен'})

@app.route('/api/available-couriers')
@login_required
def api_available_couriers():
    """API для получения доступных курьеров"""
    if not current_user.is_admin():
        return jsonify({'error': 'Доступ запрещен'}), 403
    
    # Обновляем статусы всех курьеров
    for courier in Courier.query.all():
        update_courier_load_and_status(courier.id)
    
    couriers = Courier.query.filter_by(status=CourierStatus.AVAILABLE.value).all()
    return jsonify([c.to_dict() for c in couriers])

@app.route('/api/assign-auto', methods=['POST'])
@login_required
def auto_assign_all():
    """Автоматическое распределение всех ожидающих заказов"""
    if not current_user.is_admin():
        return jsonify({'error': 'Доступ запрещен'}), 403
    
    pending_orders = Order.query.filter_by(status=OrderStatus.PENDING.value).order_by(Order.priority.desc()).all()
    
    assigned = 0
    for order in pending_orders:
        if auto_assign_order(order):
            assigned += 1
    
    return jsonify({'assigned': assigned, 'remaining': len(pending_orders) - assigned})

@app.route('/api/order/<int:order_id>')
@login_required
def api_order_details(order_id):
    """API для получения деталей заказа"""
    order = Order.query.get_or_404(order_id)
    
    if current_user.is_courier() and order.courier_id != current_user.courier_id:
        return jsonify({'error': 'Доступ запрещен'}), 403
    
    return jsonify(order.to_dict())

@app.route('/api/refresh-all', methods=['POST'])
@login_required
def refresh_all():
    """Принудительное обновление всех данных"""
    if not current_user.is_admin():
        return jsonify({'error': 'Доступ запрещен'}), 403
    
    # Обновляем всех курьеров
    for courier in Courier.query.all():
        update_courier_load_and_status(courier.id)
    
    return jsonify({'success': True, 'message': 'Все данные обновлены'})

if __name__ == '__main__':
    try:
        with app.app_context():
            db.session.execute(text('SELECT 1'))
            print("✅ Успешное подключение к PostgreSQL")
    except Exception as e:
        print(f"❌ Ошибка подключения к PostgreSQL: {e}")
        exit(1)
    
    app.run(debug=True)