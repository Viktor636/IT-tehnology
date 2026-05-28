from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from datetime import datetime, timedelta
from enum import Enum
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()

class OrderStatus(Enum):
    PENDING = "pending"
    ASSIGNED = "assigned"
    PICKED_UP = "picked_up"
    DELIVERING = "delivering"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"

class CourierStatus(Enum):
    AVAILABLE = "available"
    BUSY = "busy"
    OFFLINE = "offline"

class UserRole(Enum):
    ADMIN = "admin"
    COURIER = "courier"

class User(UserMixin, db.Model):
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    role = db.Column(db.String(20), default=UserRole.COURIER.value)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    courier_id = db.Column(db.Integer, db.ForeignKey('couriers.id'), nullable=True)
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)
    
    def is_admin(self):
        return self.role == UserRole.ADMIN.value
    
    def is_courier(self):
        return self.role == UserRole.COURIER.value
    
    def to_dict(self):
        return {
            'id': self.id,
            'username': self.username,
            'role': self.role,
            'courier_id': self.courier_id
        }

class Courier(db.Model):
    __tablename__ = 'couriers'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    vehicle_type = db.Column(db.String(50), nullable=False)
    status = db.Column(db.String(20), default=CourierStatus.AVAILABLE.value)
    current_load = db.Column(db.Integer, default=0)
    max_load = db.Column(db.Integer, default=5)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    user = db.relationship('User', backref='courier', uselist=False)
    orders = db.relationship('Order', backref='courier', lazy=True)
    
    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'phone': self.phone,
            'vehicle_type': self.vehicle_type,
            'status': self.status,
            'current_load': self.current_load,
            'max_load': self.max_load
        }

class Order(db.Model):
    __tablename__ = 'orders'
    
    id = db.Column(db.Integer, primary_key=True)
    order_number = db.Column(db.String(50), unique=True, nullable=False)
    customer_name = db.Column(db.String(100), nullable=False)
    customer_address = db.Column(db.String(200), nullable=False)
    customer_phone = db.Column(db.String(20), nullable=False)
    delivery_address = db.Column(db.String(200), nullable=False)
    status = db.Column(db.String(20), default=OrderStatus.PENDING.value)
    priority = db.Column(db.Integer, default=1)
    estimated_time = db.Column(db.Integer, default=30)  # Оценочное время в минутах
    actual_time = db.Column(db.Integer, nullable=True)  # Фактическое время доставки в минутах
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    assigned_at = db.Column(db.DateTime, nullable=True)
    picked_up_at = db.Column(db.DateTime, nullable=True)
    delivered_at = db.Column(db.DateTime, nullable=True)
    courier_id = db.Column(db.Integer, db.ForeignKey('couriers.id'), nullable=True)
    
    def to_dict(self):
        return {
            'id': self.id,
            'order_number': self.order_number,
            'customer_name': self.customer_name,
            'customer_address': self.customer_address,
            'delivery_address': self.delivery_address,
            'status': self.status,
            'priority': self.priority,
            'estimated_time': self.estimated_time,
            'actual_time': self.actual_time,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M') if self.created_at else None,
            'assigned_at': self.assigned_at.strftime('%Y-%m-%d %H:%M') if self.assigned_at else None,
            'picked_up_at': self.picked_up_at.strftime('%Y-%m-%d %H:%M') if self.picked_up_at else None,
            'delivered_at': self.delivered_at.strftime('%Y-%m-%d %H:%M') if self.delivered_at else None,
            'courier': self.courier.name if self.courier else None,
            'courier_id': self.courier_id
        }
    
    def get_time_in_status(self):
        now = datetime.utcnow()
        if self.status == OrderStatus.PENDING.value and self.created_at:
            return now - self.created_at
        elif self.status == OrderStatus.ASSIGNED.value and self.assigned_at:
            return now - self.assigned_at
        elif self.status == OrderStatus.PICKED_UP.value and self.picked_up_at:
            return now - self.picked_up_at
        elif self.status == OrderStatus.DELIVERING.value and self.picked_up_at:
            return now - self.picked_up_at
        return timedelta(0)
    
    def get_delivery_time(self):
        """Возвращает время доставки в минутах"""
        if self.actual_time:
            return self.actual_time
        elif self.delivered_at and self.assigned_at:
            return int((self.delivered_at - self.assigned_at).total_seconds() / 60)
        return None