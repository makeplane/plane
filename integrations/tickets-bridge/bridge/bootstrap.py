# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""crea (o completa) el proyecto de tickets en plane a partir del yaml.

se puede correr las veces que haga falta: solo crea lo que falta.

    python -m bridge.bootstrap
"""

from __future__ import annotations

import sys

from .config import BridgeConfig, Settings, load_config
from .keywords import normalize
from .plane_client import PlaneClient

# gris: la columna de resúmenes no tiene que llamar la atención
SUMMARY_COLOR = "#64748b"


# crea en plane el proyecto, los estados y las etiquetas que falten. se corre con: python -m bridge.bootstrap
def bootstrap(config: BridgeConfig, plane: PlaneClient, log=print) -> str:
    identifier = config.project.identifier.upper()
    project = next((p for p in plane.list_projects() if str(p.get("identifier", "")).upper() == identifier), None)
    if project is None:
        project = plane.create_project(config.project.name, identifier, config.project.description)
        log(f"+ proyecto {config.project.name} ({identifier})")
    else:
        log(f"= proyecto {config.project.name} ({identifier}) ya existe")
    project_id = str(project["id"])

    existing_states = {s["name"].lower() for s in plane.list_states(project_id)}
    wanted_states = [(state.name, state.group, state.color) for state in config.project.states]
    if config.weekly_report:
        # cuenta como terminado: los resúmenes no son trabajo pendiente
        wanted_states.append((config.weekly_report.column, "completed", SUMMARY_COLOR))
    for name, group, color in wanted_states:
        if name.lower() not in existing_states:
            plane.create_state(project_id, name, group, color)
            existing_states.add(name.lower())
            log(f"+ estado {name}")

    existing_labels = {l["name"].lower() for l in plane.list_labels(project_id)}
    wanted_labels = [(t.label, t.color, f"Equipo {t.name}") for t in config.teams] + [
        (option.label, option.color, option.description)
        for option in [*config.categories, *config.estimates, *config.difficulties, *config.alert_labels]
    ]
    for name, color, description in wanted_labels:
        if name.lower() not in existing_labels:
            plane.create_label(project_id, name, color, description)
            log(f"+ etiqueta {name}")

    members = {str(m.get("email", "")).lower(): str(m["id"]) for m in plane.list_members()}
    in_project = {str(m.get("id") or m.get("member")) for m in plane.list_project_members(project_id)}
    for team in config.teams:
        for member in team.members:
            user_id = members.get(member.email.lower())
            if user_id is None:
                log(f"! {member.email} no está en el workspace: invitalo desde Plane y volvé a correr esto")
            elif user_id not in in_project:
                plane.add_project_member(project_id, user_id)
                in_project.add(user_id)
                log(f"+ miembro {member.email}")

    known_skills = {normalize(s) for team in config.teams for member in team.members for s in member.skills}
    for skill in dict.fromkeys(s for rule in config.rules for s in rule.skills):
        if normalize(skill) not in known_skills:
            log(f"! ninguna persona tiene la habilidad '{skill}' que piden las reglas")
    return project_id


def main() -> int:
    settings = Settings.from_env()
    if not settings.plane_api_key:
        print("Falta PLANE_API_KEY (Plane > Perfil > API tokens)", file=sys.stderr)
        return 1
    config = load_config(settings.config_path)
    plane = PlaneClient(settings.plane_base_url, settings.plane_api_key, config.workspace_slug)
    try:
        project_id = bootstrap(config, plane)
    finally:
        plane.close()
    print(f"Listo. ID del proyecto: {project_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
