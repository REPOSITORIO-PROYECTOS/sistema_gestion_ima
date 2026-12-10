"""Regresiones de administración de usuarios y cajas abiertas."""

from datetime import datetime

import pytest
from sqlmodel import SQLModel, Session, create_engine

from back.gestion.admin import admin_manager
from back.modelos import CajaSesion, Empresa, Rol, Usuario
from back.security import verificar_password


@pytest.fixture
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


@pytest.fixture
def usuarios(db):
    empresa = Empresa(nombre_legal="Empresa A", cuit="20123456789")
    otra_empresa = Empresa(nombre_legal="Empresa B", cuit="20987654321")
    admin_rol = Rol(nombre="Admin")
    cajero_rol = Rol(nombre="Cajero")
    db.add_all([empresa, otra_empresa, admin_rol, cajero_rol])
    db.commit()
    db.refresh(empresa)
    db.refresh(otra_empresa)
    db.refresh(admin_rol)
    db.refresh(cajero_rol)

    admin = Usuario(nombre_usuario="admin", password_hash="hash", id_rol=admin_rol.id, id_empresa=empresa.id)
    objetivo = Usuario(nombre_usuario="objetivo", password_hash="hash", id_rol=cajero_rol.id, id_empresa=empresa.id)
    externo = Usuario(nombre_usuario="externo", password_hash="hash", id_rol=cajero_rol.id, id_empresa=otra_empresa.id)
    db.add_all([admin, objetivo, externo])
    db.commit()
    db.refresh(admin)
    db.refresh(objetivo)
    db.refresh(externo)
    return admin, objetivo, externo, admin_rol, cajero_rol


def test_admin_cambia_password_y_nombre_del_usuario_seleccionado(db, usuarios):
    admin, objetivo, _, _, _ = usuarios

    admin_manager.actualizar_password_usuario(db, objetivo.id, "NuevaClave123", admin)
    actualizado = admin_manager.modificar_nombre_usuario_administrado(db, objetivo.id, "nuevo_nombre", admin)

    assert verificar_password("NuevaClave123", actualizado.password_hash)
    assert actualizado.nombre_usuario == "nuevo_nombre"
    assert admin.nombre_usuario == "admin"


def test_no_permite_cambiar_rol_ni_archivar_con_caja_abierta(db, usuarios):
    admin, objetivo, _, admin_rol, _ = usuarios
    caja = CajaSesion(
        id_empresa=objetivo.id_empresa,
        id_usuario_apertura=objetivo.id,
        fecha_apertura=datetime.utcnow(),
        saldo_inicial=0,
        estado="ABIERTA",
    )
    db.add(caja)
    db.commit()

    with pytest.raises(ValueError, match="caja abierta"):
        admin_manager.cambiar_rol_de_usuario(db, objetivo.id, admin_rol.id, admin)
    with pytest.raises(ValueError, match="caja abierta"):
        admin_manager.desactivar_usuario(db, objetivo.id, admin)

    caja.estado = "CERRADA"
    db.add(caja)
    db.commit()
    admin_manager.cambiar_rol_de_usuario(db, objetivo.id, admin_rol.id, admin)
    admin_manager.desactivar_usuario(db, objetivo.id, admin)
    db.refresh(objetivo)
    assert objetivo.id_rol == admin_rol.id
    assert objetivo.activo is False


def test_no_permite_administrar_usuarios_de_otra_empresa(db, usuarios):
    admin, _, externo, _, _ = usuarios

    with pytest.raises(ValueError, match="otra empresa"):
        admin_manager.actualizar_password_usuario(db, externo.id, "NuevaClave123", admin)
