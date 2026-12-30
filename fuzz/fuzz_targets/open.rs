#![no_main]
#![forbid(unsafe_code)]
use libfuzzer_sys::fuzz_target;
fuzz_target!(|input: &[u8]| {
    if input.len() <= 1_048_576 {
        let _ = _native::parse(input.to_vec(), 4_194_304);
    }
});
