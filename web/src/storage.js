// Embedded browsers sometimes block storage. Keep that session in this tab.
const memory = new Map();
export const storage = (() => {
  try {
    const store = window.localStorage;
    store.setItem("twiggy-storage-check", "1");
    store.removeItem("twiggy-storage-check");
    return store;
  } catch {
    return {
      getItem: (key) => memory.get(key) ?? null,
      setItem: (key, value) => memory.set(key, String(value)),
      removeItem: (key) => memory.delete(key),
    };
  }
})();
