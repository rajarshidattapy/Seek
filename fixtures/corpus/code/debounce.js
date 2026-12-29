// Wait until the caller has been quiet for `delay` ms before running `fn`.
// Useful for search boxes, so that not every keystroke sends a request.
export function debounce(fn, delay) {
  let timer;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), delay);
  };
}
