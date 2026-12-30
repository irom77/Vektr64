// Shared by the build script and runtime loader. VKNN v1 implies QB 64.
// v2 appends an explicit little-endian output scale to the header.
pub fn parse(bytes: &[u8]) -> Result<(usize, usize, i64), String> {
    if bytes.len() < 12 || &bytes[..4] != b"VKNN" {
        return Err("not a VKNN file".into());
    }
    let word = |pos: usize| u32::from_le_bytes(bytes[pos..pos + 4].try_into().unwrap());
    let (offset, qb) = match word(4) {
        1 => (12, 64),
        2 if bytes.len() >= 16 && matches!(word(12), 512 | 1024) => (16, word(12) as i64),
        2 => return Err("missing or unsupported VKNN output scale".into()),
        version => return Err(format!("unsupported VKNN version {version}")),
    };
    let width = word(8) as usize;
    if width % 16 != 0 || !(16..=1024).contains(&width) {
        return Err(format!("unsupported hidden size {width}"));
    }
    let expected = offset + (768 + 3) * width * 2 + 4;
    if bytes.len() != expected {
        return Err(format!("wrong file length {}, expected {expected}", bytes.len()));
    }
    Ok((width, offset, qb))
}
