/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useCallback, useEffect, useState } from "react";

export type TWidgetKey = "quick" | "numbers" | "my_requests" | "unassigned" | "alerts" | "solved";

export const WIDGET_KEYS: TWidgetKey[] = ["quick", "numbers", "my_requests", "unassigned", "alerts", "solved"];

const HIDDEN_KEY = "tn-widgets-ocultos";
const ORDER_KEY = "tn-widgets-orden";

const read = (storageKey: string): TWidgetKey[] => {
  try {
    const saved: unknown = JSON.parse(window.localStorage.getItem(storageKey) ?? "[]");
    return Array.isArray(saved) ? saved.filter((key): key is TWidgetKey => WIDGET_KEYS.includes(key)) : [];
  } catch {
    return [];
  }
};

/** el orden y los ocultos de cada persona. se guardan en su navegador, no en plane */
export const useWidgetPreferences = () => {
  const [order, setOrder] = useState<TWidgetKey[]>(WIDGET_KEYS);
  const [hidden, setHidden] = useState<TWidgetKey[]>([]);

  useEffect(() => {
    const saved = read(ORDER_KEY);
    // los widgets que se sumen más adelante van al final
    setOrder([...saved, ...WIDGET_KEYS.filter((key) => !saved.includes(key))]);
    setHidden(read(HIDDEN_KEY));
  }, []);

  const saveOrder = useCallback((next: TWidgetKey[]) => {
    setOrder(next);
    window.localStorage.setItem(ORDER_KEY, JSON.stringify(next));
  }, []);

  const saveHidden = useCallback((next: TWidgetKey[]) => {
    setHidden(next);
    window.localStorage.setItem(HIDDEN_KEY, JSON.stringify(next));
  }, []);

  /** pone ``key`` en el lugar donde está ``target`` */
  const move = useCallback(
    (key: TWidgetKey, target: TWidgetKey) => {
      if (key === target) return;
      const next = order.filter((item) => item !== key);
      next.splice(order.indexOf(target), 0, key);
      saveOrder(next);
    },
    [order, saveOrder]
  );

  /** con el teclado: un lugar para atrás (-1) o para adelante (1), salteando los ocultos */
  const moveBy = useCallback(
    (key: TWidgetKey, step: -1 | 1) => {
      const visible = order.filter((item) => !hidden.includes(item));
      const target = visible[visible.indexOf(key) + step];
      if (target) move(key, target);
    },
    [order, hidden, move]
  );

  return {
    order,
    hidden,
    move,
    moveBy,
    hide: (key: TWidgetKey) => saveHidden([...hidden.filter((item) => item !== key), key]),
    showAll: () => saveHidden([]),
  };
};
