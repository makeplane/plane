/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// assets
import CoheteTiendaNegocio from "@/app/assets/images/cohete-tienda-negocio.gif?url";

// animación de carga: el cohete de tienda negocio. es la misma en tema claro y oscuro porque trae su fondo violeta
export function LogoSpinner() {
  return (
    <div className="flex items-center justify-center">
      <div className="tn-cargando">
        <img src={CoheteTiendaNegocio} alt="Cargando" className="size-20 rounded-[22%] object-contain sm:size-28" />
      </div>
    </div>
  );
}
