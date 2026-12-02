from fastapi import FastAPI, HTTPException, Depends
from sqlalchemy import create_engine, Column, Integer, String, Float
from sqlalchemy.orm import declarative_base, sessionmaker, Session
from pydantic import BaseModel, Field

app = FastAPI()

# ---------- Подключение к базе ----------

DATABASE_URL = "sqlite:///salon.db"

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

Base = declarative_base()


# ---------- SQLAlchemy-модели ----------

class Master(Base):
    __tablename__ = "masters"

    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    specialization = Column(String, nullable=False)


class ServiceModel(Base):
    __tablename__ = "services"

    id = Column(Integer, primary_key=True)
    category_id = Column(Integer, nullable=False)
    title = Column(String, nullable=False)
    desc = Column(String, nullable=False)
    duration = Column(Integer, nullable=False)
    price = Column(Float, nullable=False)


Base.metadata.create_all(bind=engine)


def seed_data():
    with SessionLocal() as db:
        if db.query(Master).count() == 0:
            db.add_all([
                Master(name="Анна", specialization="Парикмахер"),
                Master(name="Мария", specialization="Визажист"),
            ])
        if db.query(ServiceModel).count() == 0:
            db.add_all([
                ServiceModel(category_id=2, title="Маникюр классический",
                             desc="Маникюр с покрытием", duration=60, price=1500.0),
                ServiceModel(category_id=4, title="Массаж спины",
                             desc="Расслабляющий массаж", duration=60, price=2500.0),
            ])
        db.commit()


seed_data()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ---------- Pydantic-модели (задание 1) ----------

class ServiceCreate(BaseModel):
    categoryId: int
    title: str = Field(min_length=1, max_length=100)
    desc: str = Field(min_length=1, max_length=100)
    duration: int = Field(ge=30, le=180)   # от 30 минут до 3 часов (180 мин)
    price: float = Field(gt=0)             # строго больше нуля


# ---------- Код из лекции 1 ----------

appointments = []


class Appointment:
    def __init__(self, appointment_id: int, client_name: str,
                 master_id: int, service_id: int, time: str):
        self.id = appointment_id
        self.client_name = client_name
        self.master_id = master_id
        self.service_id = service_id
        self.time = time


def get_master(master_id: int):
    with SessionLocal() as db:
        return db.query(Master).filter(Master.id == master_id).first()


def get_service(service_id: int):
    with SessionLocal() as db:
        return db.query(ServiceModel).filter(ServiceModel.id == service_id).first()


SALON_OPEN_HOUR = 8
SALON_CLOSE_HOUR = 20


def is_within_working_hours(time: str) -> bool:
    try:
        hour, minute = map(int, time.split(":"))
    except ValueError:
        return False
    return SALON_OPEN_HOUR <= hour < SALON_CLOSE_HOUR and 0 <= minute < 60


def create_appointment(client_name: str,
                       master_id: int,
                       service_id: int,
                       time: str,
                       ) -> Appointment | None:
    if not client_name.strip() or master_id is None or service_id is None or not time.strip():
        return None

    if not is_within_working_hours(time):
        return None

    master = get_master(master_id)
    service = get_service(service_id)

    if master is None or service is None:
        return None

    appointment = Appointment(
        appointment_id=len(appointments) + 1,
        client_name=client_name,
        master_id=master.id,
        service_id=service.id,
        time=time,
    )
    appointments.append(appointment)
    return appointment


# ---------- Категории ----------

categories = [
    {"id": 1, "name": "Стрижки и укладки", "servicesCount": 5},
    {"id": 2, "name": "Маникюр и педикюр", "servicesCount": 5},
    {"id": 3, "name": "Брови и ресницы", "servicesCount": 4},
    {"id": 4, "name": "Спа-процедуры", "servicesCount": 4},
]


# ---------- Маршруты FastAPI ----------

# Мастера из БД

@app.get("/masters")
def list_masters(specialization: str | None = None, db: Session = Depends(get_db)):
    query = db.query(Master)
    if specialization is not None:
        query = query.filter(Master.specialization == specialization)
    masters = query.all()
    return [
        {"id": m.id, "name": m.name, "specialization": m.specialization}
        for m in masters
    ]


@app.get("/masters/{master_id}")
def get_master_by_id(master_id: int, db: Session = Depends(get_db)):
    master = db.query(Master).filter(Master.id == master_id).first()
    if master is None:
        raise HTTPException(status_code=404, detail="Master not found")
    return {"id": master.id, "name": master.name, "specialization": master.specialization}


# Услуги из БД (задания лекции 4)

@app.post("/services", status_code=201)
def create_service(data: ServiceCreate, db: Session = Depends(get_db)):
    category = next((c for c in categories if c["id"] == data.categoryId), None)
    if category is None:
        raise HTTPException(status_code=404, detail="Category not found")

    service = ServiceModel(
        category_id=data.categoryId,
        title=data.title,
        desc=data.desc,
        duration=data.duration,
        price=data.price,
    )
    db.add(service)
    db.commit()
    db.refresh(service)

    return {
        "id": service.id,
        "categoryId": service.category_id,
        "title": service.title,
        "desc": service.desc,
        "duration": service.duration,
        "price": service.price,
    }


@app.get("/services")
def list_services(db: Session = Depends(get_db)):
    return [
        {
            "id": s.id,
            "categoryId": s.category_id,
            "title": s.title,
            "desc": s.desc,
            "duration": s.duration,
            "price": s.price,
        }
        for s in db.query(ServiceModel).all()
    ]


# Категории

@app.get("/categories")
def list_categories():
    return categories


@app.get("/categories/{category_id}")
def get_category(category_id: int):
    for category in categories:
        if category["id"] == category_id:
            return category
    raise HTTPException(status_code=404, detail="Category not found")


# Записи

@app.post("/appointments", status_code=201)
def add_appointment(data: dict):
    required = ("client_name", "master_id", "service_id", "time")
    if any(field not in data for field in required):
        raise HTTPException(400, detail="Missing required fields")

    if not isinstance(data["master_id"], int) or isinstance(data["master_id"], bool):
        raise HTTPException(400, detail="master_id must be an integer")

    if get_master(data["master_id"]) is None:
        raise HTTPException(status_code=404, detail="Master not found")

    if get_service(data["service_id"]) is None:
        raise HTTPException(status_code=404, detail="Service not found")

    appointment = create_appointment(
        data["client_name"], data["master_id"],
        data["service_id"], data["time"]
    )
    if appointment is None:
        raise HTTPException(status_code=409, detail="Time is already occupied")

    return {
        "id": appointment.id,
        "client_name": appointment.client_name,
        "master_id": appointment.master_id,
        "service_id": appointment.service_id,
        "time": appointment.time,
    }


@app.get("/appointments")
def list_appointments():
    return [
        {
            "id": appointment.id,
            "client_name": appointment.client_name,
            "master_id": appointment.master_id,
            "service_id": appointment.service_id,
            "time": appointment.time,
        }
        for appointment in appointments
    ]


# ---------- Проверка заданий лекции 1 ----------

if __name__ == "__main__":
    first_appointment = create_appointment("Иванова А.А.", 1, 1, '10:00')
    second_appointment = create_appointment("Петрова А.А.", 1, 1, '11:00')

    print("Список записей:")
    for appointment in appointments:
        print(appointment.client_name, appointment.time)

    no_correct_appointment = create_appointment("", 1, 1, '12:00')
    print(len(appointments))

    no_correct_appointment = create_appointment("Сидорова А.А.", 1, 1, '00:00')
    print(len(appointments))
