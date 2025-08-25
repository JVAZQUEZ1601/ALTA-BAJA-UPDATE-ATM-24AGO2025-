from flask import Flask, render_template, request, jsonify
import sqlite3
from datetime import datetime
import webbrowser
import threading
import os

app = Flask(__name__)

# ---------- FUNCIONES BASE DE DATOS ----------
def init_db():
    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()

    # Tablas con el esquema actual (incluye sistema_operativo)
    cursor.execute('''CREATE TABLE IF NOT EXISTS historial_atm (
                        id TEXT,
                        ip TEXT,
                        marca TEXT,
                        modelo TEXT,
                        software TEXT,
                        sistema_operativo TEXT,
                        fecha_hasta TEXT,
                        usuario_actual TEXT,
                        estado TEXT,
                        fecha_baja TEXT
                    )''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS registros (
                        id TEXT PRIMARY KEY,
                        ip TEXT,
                        marca TEXT,
                        modelo TEXT,
                        software TEXT,
                        sistema_operativo TEXT,
                        fecha_hasta TEXT,
                        usuario_actual TEXT,
                        estado TEXT
                    )''')
    # Migración: agregar columna sistema_operativo si faltara
    def ensure_column(table, col, col_def):
        cursor.execute(f"PRAGMA table_info({table})")
        cols = [r[1] for r in cursor.fetchall()]
        if col not in cols:
            cursor.execute(f"ALTER TABLE {table} ADD COLUMN {col} {col_def}")

    ensure_column("registros", "sistema_operativo", "TEXT")
    ensure_column("historial_atm", "sistema_operativo", "TEXT")

    conn.commit()
    conn.close()

def get_registros():
    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()
    # Orden explícito de columnas
    cursor.execute("""
        SELECT id, ip, marca, modelo, software, sistema_operativo, fecha_hasta, usuario_actual, estado
        FROM registros
    """)
    datos = cursor.fetchall()
    conn.close()
    return datos

# ---------- RUTAS ----------
@app.route('/')
def index():
    return render_template('index.html')

# --- Login ---
@app.route('/login', methods=['GET'])
def login_page():
    return render_template('login.html')

@app.route('/login', methods=['POST'])
def login():
    data = request.json
    usuario = data.get('usuario')
    contrasena = data.get('contrasena')

    if usuario == 'admin' and contrasena == '1234':
        return jsonify({"success": True})
    else:
        return jsonify({"success": False})

# --- ABM de ATM ---
@app.route('/abm')
def abm():
    registros = get_registros()
    return render_template('index-abm.html', registros=registros)

@app.route('/reserva')
def reserva():
    registros = get_registros()
    return render_template('reserva.html', registros=registros)

@app.route('/tarjetas')
def tarjetas():
    registros = get_registros()
    return render_template('tarjetas.html', registros=registros)

@app.route('/historial-atm')
def historial_atm():
    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()
    cursor.execute("""
        SELECT id, ip, marca, modelo, software, sistema_operativo, fecha_hasta, usuario_actual, estado, fecha_baja
        FROM historial_atm
        ORDER BY datetime(fecha_baja) DESC
    """)
    historial = cursor.fetchall()
    conn.close()
    return render_template('historial-atm.html', historial=historial)

# --- Operaciones ABM ---
@app.route('/agregar', methods=['POST'])
def agregar():
    data = request.json
    fecha_actual = datetime.now().strftime('%Y-%m-%d')
    estado = "DISPONIBLE" if data['fecha_hasta'] < fecha_actual else "OCUPADO"

    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()
    try:
        cursor.execute("""
            INSERT INTO registros (id, ip, marca, modelo, software, sistema_operativo, fecha_hasta, usuario_actual, estado)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            data['id'], data['ip'], data['marca'], data['modelo'],
            data['software'], data.get('sistema_operativo', ''),
            data['fecha_hasta'], data['usuario_actual'], estado
        ))
        conn.commit()
    except sqlite3.IntegrityError:
        conn.close()
        return jsonify({"success": False, "error": "El ID ya existe. Ingrese uno diferente."})
    conn.close()
    return jsonify({"success": True, "estado": estado})

@app.route('/editar', methods=['POST'])
def editar():
    data = request.json
    fecha_actual = datetime.now().strftime('%Y-%m-%d')
    estado = "DISPONIBLE" if data['fecha_hasta'] < fecha_actual else "OCUPADO"

    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()
    cursor.execute("""
        UPDATE registros
           SET ip=?,
               marca=?,
               modelo=?,
               software=?,
               sistema_operativo=?,
               fecha_hasta=?,
               usuario_actual=?,
               estado=?
         WHERE id=?
    """, (
        data['ip'], data['marca'], data['modelo'], data['software'],
        data.get('sistema_operativo', ''), data['fecha_hasta'],
        data['usuario_actual'], estado, data['id']
    ))
    conn.commit()
    conn.close()
    return jsonify({"success": True, "estado": estado})

@app.route('/eliminar', methods=['POST'])
def eliminar():
    data = request.json
    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()

    # Selección en orden explícito
    cursor.execute("""
        SELECT id, ip, marca, modelo, software, sistema_operativo, fecha_hasta, usuario_actual, estado
        FROM registros
        WHERE id=?
    """, (data['id'],))
    reg = cursor.fetchone()

    if reg:
        fecha_baja = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cursor.execute("""
            INSERT INTO historial_atm
                (id, ip, marca, modelo, software, sistema_operativo, fecha_hasta, usuario_actual, estado, fecha_baja)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (*reg, fecha_baja))
        cursor.execute("DELETE FROM registros WHERE id=?", (data['id'],))
        conn.commit()
        conn.close()
        return jsonify({"success": True, "moved_to_historial": True})
    else:
        conn.close()
        return jsonify({"success": False, "error": "Registro no encontrado"}), 404

# --- Eliminar de historial ---
@app.route('/eliminar_historial', methods=['POST'])
def eliminar_historial():
    data = request.get_json()
    id_registro = data.get("id")

    try:
        conn = sqlite3.connect("database.db")
        cursor = conn.cursor()
        cursor.execute("DELETE FROM historial_atm WHERE id = ?", (id_registro,))
        conn.commit()
        conn.close()
        return jsonify({"success": True})
    except Exception as e:
        print("Error eliminando historial:", e)
        return jsonify({"success": False})

# --- Abrir navegador automáticamente ---
def open_browser():
    webbrowser.open("http://127.0.0.1:5000")

if __name__ == '__main__':
    init_db()
    if os.environ.get("WERKZEUG_RUN_MAIN") == "true":
        threading.Timer(1.0, open_browser).start()
    app.run(debug=True)
