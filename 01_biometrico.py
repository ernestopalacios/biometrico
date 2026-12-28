import marimo

__generated_with = "0.23.16"
app = marimo.App(width="medium", app_title="BIOMETRICO")


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    # JUSTIFICACIÓN DE ASISTENCIAS
    >Ernesto Palacios / junio-2026
    """)
    return


@app.cell
def _():
    import os
    import calendar
    import locale
    import marimo as mo
    import pandas as pd

    from datetime import date as toDate
    from datetime import datetime, time, timedelta

    from src.biometrico import config
    from src.biometrico.ingestion import scan_and_ingest
    from src.biometrico.biometricoDB import BiometricoDB
    from src.biometrico.justificar import Justificar

    from gdrive_utils import read_worksheet, read_permisos, get_all_data, build_filename, calendario
    from gdrive_utils.permisos import read_permisos
    from gdrive_utils.calendario import read_calendario

    return (
        BiometricoDB,
        Justificar,
        calendar,
        config,
        locale,
        mo,
        os,
        pd,
        read_calendario,
        read_permisos,
        read_worksheet,
        scan_and_ingest,
        toDate,
    )


@app.cell
def _(BiometricoDB, config):
    # 1. Conexión a DuckDB (MotherDuck)
    db_con = config.init_duckdb()
    cloud_db = BiometricoDB(db_con)
    return cloud_db, db_con


@app.cell
def _(config):
    # 2. Conexión a MongoDB (para las Órdenes de Trabajo - OTs)
    mongo_collection = config.init_mongo_collection()
    return (mongo_collection,)


@app.cell
def _(config):
    # 3. Conexión a Delta Lake (Ibis + DuckDB backend, secret R2 registrado)
    ibis_con, delta_table = config.init_delta_table()
    return (delta_table,)


@app.cell(hide_code=True)
def _(mo):
    mo.callout(
        mo.md("**✅ Conectado** a las base de datos: DuckDB 🦆 MongoDB 🍃, Delta Lake: 🪣 "),
        kind="success",title="CONEXION CON LA NUBE"
    )
    return


@app.cell
def _2_ingesta(os, scan_and_ingest):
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
def _(dfs_validos, pd):
    df_marcas = pd.concat(dfs_validos, ignore_index=True)
    df_marcas.to_pickle("df_marcas.pkl")

    #df_marcas = pd.read_pickle("df_marcas.pkl")
    return (df_marcas,)


@app.cell
def subir_marcas(cloud_db, df_marcas):
    cloud_db.upsert_marcas(df_marcas)
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## Carga dinámica desde Google Drive
    """)
    return


@app.cell
def _(config, mo):
    gdrive_config = config.init_gdrive_config()

    btn_refresh_Gdrive = mo.ui.button(
        label="🔄 Actualizar datos de GDrive",
        value=0,
        on_click=lambda count: count + 1,
        kind="neutral",
    )
    btn_refresh_Gdrive
    return btn_refresh_Gdrive, gdrive_config


@app.cell
def gdrive_load(
    btn_refresh,
    btn_refresh_Gdrive,
    gdrive_config,
    mo,
    read_calendario,
    read_permisos,
    read_worksheet,
):
    # Fuerza la re-ejecución al hacer clic
    _ = btn_refresh_Gdrive.value

    _error_msg = None
    df_personal = None
    df_permisos = None

    try:
        df_personal = read_worksheet(gdrive_config)
        df_permisos = read_permisos(gdrive_config)
        dict_calendario = read_calendario(gdrive_config)
        df_permisos = df_permisos.explode("Persona", ignore_index=True)

        df_personal["USER_ID"] = df_personal["USER_ID"].astype(str)
        _status_ui = mo.callout(
            mo.md(f"✅ Datos cargados desde GDrive (Actualización #{btn_refresh.value})"),
            kind="success",
        )
    except Exception as e:
        _error_msg = str(e)

    # Si hubo error, detiene esta celda y todas las que dependan de sus DataFrames
    mo.stop(
        _error_msg is not None,
        output=mo.callout(
            mo.md(f"❌ **No se pudo leer desde Google Drive > Iniciales:** {_error_msg}\n\n*Ejecución del notebook detenida.*"),
            kind="danger",
        ),
    )

    _status_ui
    return (df_personal,)


@app.cell
def _(
    Justificar,
    cloud_db,
    db_con,
    delta_table,
    df_marcas,
    df_personal,
    mo,
    mongo_collection,
):
    # Dependency Injection: Pasamos las conexiones y los DFs base
    # Crea la tabla en base a: Marcas.pdf y Ots.pdf (delta-Lake)
    justificador = Justificar(
        db_con=db_con,
        delta_table=delta_table,
        mongo_collection=mongo_collection,
        df_marcas=df_marcas,
        df_personal=df_personal
    )
    try:
        df_justif = justificador.build()
        cloud_db.insert_new_justificaciones(df_justif)

        _result_ui = mo.vstack([
            mo.md("### ✅ Nuevas Justificaciones Generadas"),
            mo.ui.table(df_justif)
        ])

    except ValueError as e:
        _result_ui = mo.md(f"ℹ️ **Aviso:** {str(e)}")
    except Exception as e:
        _result_ui = mo.md(f"❌ **Error en el proceso:** {str(e)}")

    _result_ui
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    # Seleccionar personal
    """)
    return


@app.cell
def picker_1(mo):
    # 1. Estado Persistente
    get_seleccion, set_seleccion = mo.state([])
    get_grupos_activos, set_grupos_activos = mo.state([])
    return get_grupos_activos, get_seleccion, set_grupos_activos, set_seleccion


@app.cell
def picker_2(df_personal, mo, pd):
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
def picker_3(mo, set_grupos_activos, ui_grupo):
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
def picker_4(df_selector, get_grupos_activos, get_seleccion, mo, pd):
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
def picker_5(mo, personal_disponible, set_seleccion, ui_personal):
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
def picker_6(get_seleccion, mo, pd):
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
def picker_7(mo, set_seleccion, ui_seleccion):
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
def picker_ui(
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
    # Seleccione las fechas para el reporte de asistencia
    """)
    return


@app.cell
def date_1(locale, mo):
    # 1. confirmation state

    try:
        locale.setlocale(locale.LC_TIME, "es_EC.UTF-8")
    except locale.Error:
        pass

    # Stores the confirmed (start_date, end_date) tuple; None until ACEPTAR is clicked
    get_rango_confirmado, set_rango_confirmado = mo.state(None)
    return get_rango_confirmado, set_rango_confirmado


@app.cell
def date_picker(calendar, mo, toDate):
    # 2. Date range picker

    _today = toDate.today()
    _first_day = _today.replace(day=1)
    _last_day = _today.replace(day=calendar.monthrange(_today.year, _today.month)[1])

    date_picker = mo.ui.date_range(
        start=toDate(_today.year - 1, 1, 1),
        stop=toDate(_today.year + 1, 12, 31),
        value=(_first_day, _last_day),
        label="📅 Rango del Reporte",
    )

    mo.vstack([
        mo.md("## 1. Seleccione el rango de fechas para el Informe"),
        date_picker,
    ])
    return (date_picker,)


@app.cell
def date_3(date_picker, mo, set_rango_confirmado):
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
def date_5(
    btn_aceptar,
    calendar,
    date_picker,
    get_rango_confirmado,
    mo,
    toDate,
):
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
            _mes_tiene_rango = (toDate(_year, _month, 1) <= _fin) and (toDate(_year, _month, _last_dom) >= _inicio)
            _title_color = _accent if _mes_tiene_rango else "inherit"
            _title_opacity = "1" if _mes_tiene_rango else "0.78"
            _line_color = _accent if _mes_tiene_rango else "rgba(148, 163, 184, 0.40)"

            _cells = []
            for _week in _cal.monthdayscalendar(_year, _month):
                for _col_idx, _day in enumerate(_week):
                    if _day == 0:
                        _cells.append("<div></div>")
                        continue

                    _d = toDate(_year, _month, _day)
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
