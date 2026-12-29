# gh-actions-from-csv

Define tus workflows de **GitHub Actions en una hoja de cálculo (CSV)** y genera el `yml` listo para usar. Sin plantillas repetitivas ni copiar y pegar entre repositorios.

Parte de las herramientas abiertas de [Carlo Peace Studio](https://www.getly.store/es/store/carlo-peace-studio-mxc1iwbt?sref=carlo-peace-studio-mxc1iwbt): versión open-source del recurso *Generador de workflows CI desde CSV*. El CLI usa **solo la biblioteca estándar de Python**.

## Formato del CSV

| Columna | Obligatoria | Descripción |
|---|---|---|
| `job` | ✅ | Identificador del job (`[A-Za-z_][A-Za-z0-9_-]*`). Las filas con el mismo `job` agrupan sus steps. |
| `step_name` | ✅ | Nombre legible del paso. |
| `uses` | uno de `uses`/`run` | Acción a ejecutar, p. ej. `actions/checkout@v7`. |
| `run` | uno de `uses`/`run` | Comando de shell (puede ser multilínea entre comillas). |
| `with` | no | Parámetros `clave=valor` separados por `;`, p. ej. `python-version=3.12;cache=pip`. |
| `runs_on` | no | Runner del job (se toma de la primera fila que lo indique; por defecto `ubuntu-latest`). |
| `needs` | no | Jobs de los que depende, separados por `,` (se valida que existan y que no haya ciclos). |

Ver ejemplo completo en [`examples/ci.csv`](examples/ci.csv).

## Uso

```bash
python gh_actions_from_csv.py examples/ci.csv -o .github/workflows/ci.yml --name "CI del estudio"
python gh_actions_from_csv.py examples/ci.csv --on push,workflow_dispatch
```

Opciones: `-o/--output` (por defecto `.github/workflows/ci.yml`), `--name` y `--on` (eventos separados por coma; por defecto `push,pull_request`).

El YAML generado usa comillas dobles compatibles con JSON para los escalares, por lo que los comandos con `"`, `$` o `:` no rompen el archivo. Los comandos multilínea se emiten como bloque literal (`run: |`).

## Validaciones

- Columnas obligatorias `job` y `step_name`.
- Cada paso tiene exactamente `uses` o `run`.
- `with` con formato `clave=valor`.
- Dependencias `needs` existentes, sin auto-referencias ni ciclos.

## Tests

```bash
python -m pip install -r requirements.txt
python -m pytest -q
ruff check .
```

## Limitaciones conocidas

- No genera `matrix`, `env`, `secrets`, `services` ni `concurrency`.
- `runs_on` y `needs` se leen de la primera fila de cada job que los declara.

## Contribuir

Consulta la guía y plantillas en [carlopaz/.github](https://github.com/carlopaz/.github).

## Licencia

MIT — ver [LICENSE](LICENSE). Hecho con calma y propósito.
