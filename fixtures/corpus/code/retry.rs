use std::{thread, time::Duration};

/// Calls `operation` until it succeeds, doubling the pause after each failure.
pub fn with_backoff<T, E>(attempts: u32, mut operation: impl FnMut() -> Result<T, E>) -> Result<T, E> {
    let mut pause = Duration::from_millis(100);
    for _ in 1..attempts {
        if let Ok(value) = operation() {
            return Ok(value);
        }
        thread::sleep(pause);
        pause *= 2;
    }
    operation()
}
