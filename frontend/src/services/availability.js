let unavailable = false;
const listeners = new Set();

export function serviceUnavailable() {
  return unavailable;
}

export function subscribeToAvailability(listener) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function setServiceUnavailable(value) {
  if (unavailable === value) return;
  unavailable = value;
  listeners.forEach(listener => listener());
}
