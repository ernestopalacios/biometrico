import marimo

__generated_with = "0.23.16"
app = marimo.App(width="medium", app_title="BIOMETRICO")


@app.cell
def _():
    import marimo as mo
    import calendar
    import locale
    import duckdb
    import ibis
    import pymongo

    import os
    from urllib.parse import urlparse
    from datetime import date, datetime, time, timedelta
    import pandas as pd

    from src.biometrico.ingestion import scan_and_ingest
    from src.biometrico.biometricoDB import BiometricoDB
    from src.biometrico.justificar import Justificar
    from gdrive_utils import GDriveConfig, read_worksheet, get_all_data, build_filename, calendario, read_permisos

    from gdrive_utils.permisos import read_permisos
    from gdrive_utils.calendario import read_calendario

    # Cargar las variables de entorno desde el archivo .env
    from dotenv import load_dotenv
    load_dotenv()
    return (
        BiometricoDB,
        GDriveConfig,
        Justificar,
        calendar,
        date,
        duckdb,
        ibis,
        mo,
        os,
        pd,
        pymongo,
        read_calendario,
        read_permisos,
        read_worksheet,
        scan_and_ingest,
        urlparse,
    )


@app.cell
def _(duckdb):
    # 1. Conexión a DuckDB (MotherDuck)

    try:
        # Connects to MotherDuck and opens the 'biometrico' database
        db_con = duckdb.connect('md:biometrico')
        print("Conexión exitosa a MotherDuck: DB 'biometrico'")
    except Exception as e:
        print(f"Error connecting to MotherDuck: {e}")
    return (db_con,)


@app.cell
def _(os, pymongo):
    # 2. Conexión a MongoDB (para las Órdenes de Trabajo - OTs)
    # El esquema esperado es la versión "0.3.0" [6]
    mongo_client = pymongo.MongoClient(os.environ["MONGO_URI"])
    mongo_collection = mongo_client["eerssa"]["ot_v30"]
    return (mongo_collection,)


@app.cell
def _(os):
    # 3. Conexión a Delta Lake usando Ibis
    # Pasamos un objeto 'ibis table' ya inicializado
    # Nota: Ajusta la ruta y opciones según tu configuración de R2/S3
    table_path = f"s3://{os.environ['R2_BUCKET']}/delta_v30"
    storage_options = {
        "key": os.environ["R2_KEY"],
        "secret": os.environ["R2_SECRET"],
        "endpoint_url": os.environ["R2_ENDPOINT"],
        "AWS_REGION": "auto",
        "AWS_S3_ALLOW_UNSAFE_RENAME": "true"
    }
    return (table_path,)


@app.cell
def _(ibis, os, urlparse):
    # 2. Ibis Backend con DuckDB y configuración de R2
    # Conectamos Ibis al backend de DuckDB
    ibis_con = ibis.duckdb.connect()

    # Sanitizar el endpoint: DuckDB espera solo el hostname para el parámetro ENDPOINT
    _raw_endpoint = os.environ.get("R2_ENDPOINT", "")
    # Si el usuario puso https://, lo removemos para evitar el error https://https://
    _parsed_url = urlparse(_raw_endpoint)
    _clean_endpoint = _parsed_url.netloc if _parsed_url.netloc else _raw_endpoint
    # Configuramos las credenciales de R2 
    # directamente en DuckDB usando un SECRET [2, 3]
    ibis_con.con.execute(f"""
        CREATE SECRET r2_secret (
            TYPE S3,
            KEY_ID '{os.environ["R2_KEY"]}',
            SECRET '{os.environ["R2_SECRET"]}',
            ENDPOINT '{_clean_endpoint}',
            URL_STYLE 'path',
            REGION 'auto'
        );
    """)
    return (ibis_con,)


@app.cell
def _(ibis_con, table_path):
    delta_table = ibis_con.read_delta(table_path)
    return (delta_table,)


@app.cell(hide_code=True)
def _(mo):
    mo.callout(
        mo.md(f"**✅ Conectado** a las base de datos: DuckDB 🦆 MongoDB 🍃, Delta Lake: 🪣 "),
        kind="success",
    )
    return


@app.cell
def _(os, scan_and_ingest):
    # ==========================================
    # Ejemplo de uso (esto iría en tu notebook Marimo o script principal)
    # ==========================================
    if __name__ == "__main__":
        # Obtener la ruta desde .env, con un fallback de seguridad
        #                    "PDF_TEST_PATH"
        #                    "PDF_FILE_PATH"
        env_path = os.getenv("PDF_FILE_PATH", "~/OneDrive/01 JEZO/00 Asistencia Biometrico")

        dfs_validos, archivos_malos = scan_and_ingest(
            base_path_str=env_path, 
            regex_pattern=r"^\d{2}-\d{2}\s", 
            ext=".pdf"
        )

        print("\n--- RESUMEN DE LA INGESTA ---")
        print(f"Total de archivos procesados exitosamente: {len(dfs_validos)}")

        if archivos_malos:
            print(f"\n⚠️ ATENCIÓN: Hubo {len(archivos_malos)} archivos fallidos/descartados:")
            for malo in archivos_malos:
                print(f" - {malo}")
    return (dfs_validos,)


@app.cell
def _(dfs_validos):
    dfs_validos[3]
    return


@app.cell
def _(pd):
    #df_final = pd.concat(dfs_validos, ignore_index=True)
    #df_final.to_pickle("df_final.pkl")

    df_final = pd.read_pickle("df_final.pkl")
    return (df_final,)


@app.cell
def _(df_final):
    df_final['user_id'].unique()
    return


@app.cell
def _():
    return


@app.cell
def _(BiometricoDB, db_con):
    cloud_db = BiometricoDB(db_con)
    return (cloud_db,)


@app.cell
def _(cloud_db, df_final):
    cloud_db.upsert_marcas(df_final)
    return


@app.cell
def _(GDriveConfig, read_worksheet):
    config = GDriveConfig()

    df_personal = read_worksheet(config)
    df_personal["USER_ID"] = df_personal["USER_ID"].astype(str)
    df_personal
    return config, df_personal


@app.cell
def _(
    Justificar,
    db_con,
    delta_table,
    df_final,
    df_personal,
    mo,
    mongo_collection,
):

    # Dependency Injection: Pasamos las conexiones y los DFs base [1, 8, 11]
    justificador = Justificar(
        db_con=db_con, # Conexión a MotherDuck/DuckDB para la tabla 'justificacion'
        delta_table=delta_table, # Tabla Ibis ya inicializada
        mongo_collection=mongo_collection,
        df_marcas=df_final,
        df_personal=df_personal
    )
    try:
        # El método build() orquestra el filtrado y enriquecimiento [1, 10]
        df_justif = justificador.build()
        #cloud_db.insert_new_justificaciones(df_justif)

        # UI para mostrar el resultado en Marimo [12, 13]
        result_ui = mo.vstack([
            mo.md("### ✅ Nuevas Justificaciones Generadas"),
            mo.ui.table(df_justif)
        ])

    except ValueError as e:
        # Capturamos NoNewRowsError si todas las filas ya están en la DB [1, 10, 14]
        result_ui = mo.md(f"ℹ️ **Aviso:** {str(e)}")
    except Exception as e:
        # Manejo de errores de conexión (Mongo/Delta/R2) [10, 14]
        result_ui = mo.md(f"❌ **Error en el proceso:** {str(e)}")

    result_ui
    return (df_justif,)


@app.cell
def _(df_justif):
    df_justif.info()
    return


@app.cell
def _(cloud_db, df_justif):
    cloud_db.insert_new_justificaciones(df_justif)
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    # Test de GDrive get Permisos
    """)
    return


@app.cell
def _(config, read_permisos):
    df_permisos = read_permisos(config)
    df_permisos = df_permisos.explode("Persona", ignore_index=True)
    df_permisos
    return


@app.cell
def _(config, read_calendario):
    df_calendario = read_calendario(config)
    df_calendario
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ### Date Picker
    """)
    return


@app.cell
def _(mo):
    # 1. Estado Persistente
    get_seleccion, set_seleccion = mo.state([])
    get_grupos_activos, set_grupos_activos = mo.state([])
    return get_grupos_activos, get_seleccion, set_grupos_activos, set_seleccion


@app.cell
def _(df_personal, mo, pd):
    # 2. Limpieza de datos

    df_selector = df_personal.dropna(subset=["CUADRILLA_CORTO", "NOMBRE"]).copy()
    df_selector["CUADRILLA_CORTO"] = df_selector["CUADRILLA_CORTO"].astype(str).str.strip()
    df_selector["NOMBRE"] = df_selector["NOMBRE"].astype(str).str.strip()
    df_selector = df_selector[
        (df_selector["CUADRILLA_CORTO"] != "") & (df_selector["NOMBRE"] != "")
    ]

    _col_orden = next(
        (c for c in df_selector.columns if c.startswith("ORDEN_CUADRIL")),
        None,
    )
    if _col_orden:
        _grupos_lista = (
            df_selector.sort_values(_col_orden)["CUADRILLA_CORTO"]
            .drop_duplicates()
            .tolist()
        )
    else:
        _grupos_lista = sorted(df_selector["CUADRILLA_CORTO"].unique().tolist())

    ui_grupo = mo.ui.table(
        data=pd.DataFrame({"CUADRILLA_CORTO": _grupos_lista}),
        selection="multi",
        pagination=False,
        show_column_summaries=False,
        show_data_types=False,
        label="GRUPO",
    )
    return df_selector, ui_grupo


@app.cell
def _(mo, set_grupos_activos, ui_grupo):
    # 3. Botón actualizar
    _grupos_marcados = (
        ui_grupo.value["CUADRILLA_CORTO"].tolist()
        if len(ui_grupo.value) > 0
        else []
    )

    btn_actualizar = mo.ui.button(
        label="🔄",
        kind="neutral",
        on_click=lambda _: set_grupos_activos(_grupos_marcados),
    )
    return (btn_actualizar,)


@app.cell
def _(df_selector, get_grupos_activos, get_seleccion, mo, pd):
    # 4. Lista Personal

    _grupos = get_grupos_activos()
    _ya_seleccionados = set(get_seleccion())

    _df_p = df_selector[
        df_selector["CUADRILLA_CORTO"].isin(_grupos)
        & ~df_selector["NOMBRE"].isin(_ya_seleccionados)
    ]
    personal_disponible = _df_p["NOMBRE"].drop_duplicates().tolist()

    ui_personal = mo.ui.table(
        data=pd.DataFrame({"NOMBRE": personal_disponible}),
        selection="multi",
        pagination=False,
        show_column_summaries=False,
        show_data_types=False,
        label=f"PERSONAL ({len(personal_disponible)})",
    )
    return personal_disponible, ui_personal


@app.cell
def _(mo, personal_disponible, set_seleccion, ui_personal):
    # 5. Botones de Selección

    _marcados_p = (
        ui_personal.value["NOMBRE"].tolist()
        if len(ui_personal.value) > 0
        else []
    )

    btn_add_all = mo.ui.button(
        label="\>\>",
        tooltip="Agregar todos de PERSONAL a SELECCIÓN",
        kind="neutral",
        on_click=lambda _: set_seleccion(
            lambda actual: list(dict.fromkeys(actual + personal_disponible))
        ),
    )

    btn_add_one = mo.ui.button(
        label="▶",
        tooltip="Agregar seleccionados de PERSONAL a SELECCIÓN",
        kind="neutral",
        on_click=lambda _: set_seleccion(
            lambda actual: list(dict.fromkeys(actual + _marcados_p))
        ),
    )
    return btn_add_all, btn_add_one


@app.cell
def _(get_seleccion, mo, pd):
    # 6. Lista de selección

    nombres_seleccionados = get_seleccion()

    ui_seleccion = mo.ui.table(
        data=pd.DataFrame({"NOMBRE": nombres_seleccionados}),
        selection="multi",
        pagination=False,
        show_column_summaries=False,
        show_data_types=False,
        label=f"SELECCIÓN ({len(nombres_seleccionados)})",
    )
    return nombres_seleccionados, ui_seleccion


@app.cell
def _(mo, set_seleccion, ui_seleccion):
    # 7. Boton retiro de seleccion

    _marcados_s = (
        ui_seleccion.value["NOMBRE"].tolist()
        if len(ui_seleccion.value) > 0
        else []
    )

    btn_remove = mo.ui.button(
        label="◀",
        tooltip="Retirar seleccionados de SELECCIÓN",
        kind="danger",
        on_click=lambda _: set_seleccion(
            lambda actual: [n for n in actual if n not in _marcados_s]
        ),
    )
    return (btn_remove,)


@app.cell
def _(
    btn_actualizar,
    btn_add_all,
    btn_add_one,
    btn_remove,
    mo,
    ui_grupo,
    ui_personal,
    ui_seleccion,
):
    mo.hstack(
        [
            ui_grupo,
            mo.vstack([btn_actualizar], justify="center"),
            ui_personal,
            mo.vstack([btn_add_all, btn_add_one, btn_remove], justify="center", gap=0.5),
            ui_seleccion,
        ],
        justify="start",
        align="center",
        gap=1,
    )
    return


@app.cell
def _(df_selector, nombres_seleccionados):
    df_seleccion = df_selector[df_selector["NOMBRE"].isin(nombres_seleccionados)].copy()
    nombres_seleccionados
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    # Selector de Fechas
    """)
    return


@app.cell
def _(mo):
    # 1. confirmation state

    from datetime import timedelta
    import calendar
    import locale

    try:
        locale.setlocale(locale.LC_TIME, "es_EC.UTF-8")
    except locale.Error:
        pass

    # Stores the confirmed (start_date, end_date) tuple; None until ACEPTAR is clicked
    get_rango_confirmado, set_rango_confirmado = mo.state(None)
    return calendar, get_rango_confirmado, set_rango_confirmado


@app.cell
def _(calendar, date, mo):
    # 2. Date range picker

    _today = date.today()
    _first_day = _today.replace(day=1)
    _last_day = _today.replace(day=calendar.monthrange(_today.year, _today.month)[1])

    date_picker = mo.ui.date_range(
        start=date(_today.year - 1, 1, 1),
        stop=date(_today.year + 1, 12, 31),
        value=(_first_day, _last_day),
        label="📅 Rango del Reporte",
    )

    mo.vstack([
        mo.md("## 1. Seleccione el rango de fechas para el Informe"),
        date_picker,
    ])
    return (date_picker,)


@app.cell
def _(date_picker, mo, set_rango_confirmado):
    # 3. Boton de ACEPTAR

    _rango_actual = tuple(date_picker.value)
    _rango_invalido = _rango_actual[1] < _rango_actual[0]

    btn_aceptar = mo.ui.button(
        label="ACEPTAR",
        kind="success",
        disabled=_rango_invalido,
        on_click=lambda _: set_rango_confirmado(_rango_actual),
    )
    return (btn_aceptar,)


@app.cell
def _(date_picker, get_rango_confirmado, mo):
    # 4. Detiene ejecucion hasta aceptar

    _confirmado = get_rango_confirmado()
    _rango_sel = tuple(date_picker.value)
    _pendiente = (_confirmado is None) or (_confirmado != _rango_sel)

    mo.stop(
        _pendiente,
        output=mo.callout(
            mo.md(
                "⏸️ Selecciona el rango correcto y presiona **ACEPTAR** para continuar."
                if _confirmado is None
                else "⚠️ **Fechas modificadas sin confirmar.** Presiona **ACEPTAR** para ejecutar con el nuevo rango."
            ),
            kind="warn",
        ),
    )

    reporte_inicia, reporte_finaliza = _confirmado

    mo.callout(
        mo.md(f"✅ Rango confirmado: **{reporte_inicia:%d/%m/%Y}** → **{reporte_finaliza:%d/%m/%Y}**"),
        kind="success",
    )
    return


@app.cell
def _(btn_aceptar, calendar, date, date_picker, get_rango_confirmado, mo):
    _inicio, _fin = tuple(date_picker.value)
    _dias = (_fin - _inicio).days + 1
    _txt_dias = "día" if _dias == 1 else "días"
    _es_confirmado = get_rango_confirmado() == (_inicio, _fin)

    _accent = "#10b981" if _es_confirmado else "#f59e0b"
    _endpoint_bg = "#059669" if _es_confirmado else "#d97706"
    _range_bg = "rgba(16, 185, 129, 0.30)" if _es_confirmado else "rgba(245, 158, 11, 0.28)"
    _border = "rgba(16, 185, 129, 0.55)" if _es_confirmado else "rgba(245, 158, 11, 0.55)"
    _bg = "rgba(16, 185, 129, 0.08)" if _es_confirmado else "rgba(245, 158, 11, 0.07)"
    _estado_txt = "Confirmado" if _es_confirmado else "Pendiente de confirmar"

    _MESES_ES = [
        "", "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
        "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
    ]
    _DIAS_ES = ["Lu", "Ma", "Mi", "Ju", "Vi", "Sa", "Do"]
    _cal = calendar.Calendar(firstweekday=0)  # Lunes primero

    _header_days = "".join(
        f'<div style="font-size:0.70rem; font-weight:600; opacity:0.65; padding:2px 0;">{d}</div>'
        for d in _DIAS_ES
    )

    _years_html = []
    for _year in range(_inicio.year, _fin.year + 1):
        _months_html = []
        for _month in range(1, 13):
            _last_dom = calendar.monthrange(_year, _month)[1]
            _mes_tiene_rango = (date(_year, _month, 1) <= _fin) and (date(_year, _month, _last_dom) >= _inicio)
            _title_color = _accent if _mes_tiene_rango else "inherit"
            _title_opacity = "1" if _mes_tiene_rango else "0.78"
            _line_color = _accent if _mes_tiene_rango else "rgba(148, 163, 184, 0.40)"

            _cells = []
            for _week in _cal.monthdayscalendar(_year, _month):
                for _col_idx, _day in enumerate(_week):
                    if _day == 0:
                        _cells.append("<div></div>")
                        continue

                    _d = date(_year, _month, _day)
                    _style = "font-size:0.74rem; line-height:1.65; padding:1px 0; text-align:center;"

                    if _d == _inicio == _fin:
                        _style += f"background:{_endpoint_bg}; color:#fff; font-weight:700; border-radius:6px;"
                    elif _d == _inicio:
                        _style += f"background:{_endpoint_bg}; color:#fff; font-weight:700; border-radius:6px 0 0 6px;"
                    elif _d == _fin:
                        _style += f"background:{_endpoint_bg}; color:#fff; font-weight:700; border-radius:0 6px 6px 0;"
                    elif _inicio < _d < _fin:
                        _rad_l = "5px" if (_day == 1 or _col_idx == 0) else "0"
                        _rad_r = "5px" if (_day == _last_dom or _col_idx == 6) else "0"
                        _style += (
                            f"background:{_range_bg}; font-weight:600; "
                            f"border-radius:{_rad_l} {_rad_r} {_rad_r} {_rad_l};"
                        )
                    else:
                        _op = "0.50" if _col_idx >= 5 else "0.78"
                        _style += f"opacity:{_op};"

                    _cells.append(f'<div title="{_d.isoformat()}" style="{_style}">{_day}</div>')

            _months_html.append(f"""
            <div style="min-width:0;">
                <div style="
                    font-size:0.95rem;
                    font-weight:600;
                    color:{_title_color};
                    opacity:{_title_opacity};
                    border-bottom:1px solid {_line_color};
                    padding-bottom:3px;
                    margin-bottom:5px;
                ">{_MESES_ES[_month]}</div>
                <div style="display:grid; grid-template-columns:repeat(7, 1fr); text-align:center;">
                    {_header_days}
                </div>
                <div style="display:grid; grid-template-columns:repeat(7, 1fr); row-gap:2px;">
                    {"".join(_cells)}
                </div>
            </div>
            """)

        _years_html.append(f"""
        <div style="margin-top:14px;">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:10px;">
                <span style="font-size:1.05rem; font-weight:700; opacity:0.9;">Calendario {_year}</span>
                <span style="display:inline-flex; gap:14px; font-size:0.75rem; opacity:0.8;">
                    <span><span style="display:inline-block; width:10px; height:10px; background:{_endpoint_bg}; border-radius:2px; vertical-align:middle; margin-right:4px;"></span>Inicio / Fin</span>
                    <span><span style="display:inline-block; width:10px; height:10px; background:{_range_bg}; border-radius:2px; vertical-align:middle; margin-right:4px;"></span>En rango</span>
                    <span style="color:{_accent}; font-weight:600;">● {_estado_txt}</span>
                </span>
            </div>
            <div style="
                display:grid;
                grid-template-columns:repeat(3, minmax(180px, 1fr));
                gap:18px 24px;
                overflow-x:auto;
                padding:16px 18px;
                border-radius:10px;
                border:1px solid rgba(148, 163, 184, 0.28);
                background:rgba(148, 163, 184, 0.04);
            ">
                {"".join(_months_html)}
            </div>
        </div>
        """)

    _barra_resumen = mo.Html(f"""
    <div style="
        display: inline-flex;
        align-items: center;
        gap: 20px;
        padding: 10px 18px;
        border-radius: 10px;
        border: 1.5px solid {_border};
        background: {_bg};
        white-space: nowrap;
        overflow-x: auto;
        max-width: 100%;
        box-sizing: border-box;
    ">
        <span style="font-size: 0.95rem;">
            <strong>{_inicio:%A, %d %B %Y}</strong>
            <span style="opacity: 0.55; padding: 0 8px;">→</span>
            <strong>{_fin:%A, %d %B %Y}</strong>
        </span>
        <span style="width: 1px; height: 28px; background: rgba(148, 163, 184, 0.35);"></span>
        <span style="display: inline-flex; align-items: baseline; gap: 6px;">
            <span style="font-size: 2.2rem; font-weight: 800; line-height: 1; color: {_accent};">{_dias}</span>
            <span style="font-size: 0.85rem; font-weight: 700; opacity: 0.8; text-transform: uppercase; letter-spacing: 0.04em;">{_txt_dias}</span>
        </span>
    </div>
    """)

    mo.vstack([
        mo.hstack([_barra_resumen, btn_aceptar], align="center", justify="start", gap=0.75),
        mo.Html("".join(_years_html)),
    ])
    return


if __name__ == "__main__":
    app.run()
