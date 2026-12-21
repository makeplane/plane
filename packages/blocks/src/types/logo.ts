export type Logo = {
  in_use: "emoji" | "icon";
  emoji?: {
    value?: string;
    url?: string;
  };
  icon?: {
    name?: string;
    color?: string;
    background_color?: string;
  };
};

/** @deprecated Use Logo instead. */
export type TLogoProps = Logo;
