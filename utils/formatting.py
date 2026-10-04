def format_size(size_in_bytes: int) -> str:
    """Converts bytes to a human-readable format (e.g., MB, GB)."""
    if size_in_bytes == 0:
        return "0 B"
        
    names = ("B", "KB", "MB", "GB", "TB")
    i = 0
    size = float(size_in_bytes)
    
    while size >= 1024 and i < len(names) - 1:
        size /= 1024.0
        i += 1
        
    if i == 0:
        return f"{int(size)} {names[i]}"
    return f"{size:.1f} {names[i]}"

def format_duration(seconds: int) -> str:
    """Converts seconds into MM:SS format."""
    m, s = divmod(seconds, 60)
    return f"{m}:{s:02d}"