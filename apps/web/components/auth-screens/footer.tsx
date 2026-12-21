import React from "react";

const PARTNER_LOGOS: {
  id: string;
  name: string;
  src: string;
  imageClassName: string;
}[] = [
  {
    id: "zanelimu",
    name: "ZanElimu",
    src: "/partners/zanelimu.png",
    imageClassName: "max-h-14",
  },
  {
    id: "zanzibar-college-of-health-and-technology",
    name: "Zanzibar College of Health and Technology",
    src: "/partners/zanzibar-college-of-health-and-technology.png",
    imageClassName: "max-h-12",
  },
  {
    id: "zrcp",
    name: "Zanzibar Research Centre for Socio-Economic and Policy Analysis (ZRCP)",
    src: "/partners/zrcp.png",
    imageClassName: "max-h-12 max-w-[8.5rem]",
  },
  {
    id: "nyota-tech-hub",
    name: "Nyota Tech Hub",
    src: "/partners/nyota-tech-hub.png",
    imageClassName: "max-h-12",
  },
];

export function AuthFooter() {
  return (
    <div className="flex w-full flex-col items-center gap-6">
      <span className="text-body-xs-regular whitespace-nowrap text-tertiary">
        {/* i18n-ignore: rebranded product name */}
        Join 10,000+ teams building with Taskika
      </span>
      <div className="flex w-full flex-wrap items-center justify-center gap-4">
        {PARTNER_LOGOS.map((partner) => (
          <div
            className="flex h-16 items-center justify-center rounded-lg border border-subtle bg-white px-3"
            key={partner.id}
          >
            <img
              src={partner.src}
              alt={partner.name}
              className={`${partner.imageClassName} w-auto object-contain`}
              loading="lazy"
            />
          </div>
        ))}
      </div>
    </div>
  );
}
