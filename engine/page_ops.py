"""Pure page-grid selection/reorder helpers."""
def moved_order(count,source,target,selected=()):
    if not 0<=source<count or not 0<=target<count:raise IndexError("Invalid page")
    group=sorted(set(selected)) if source in selected else [source]
    if any(i<0 or i>=count for i in group):raise IndexError("Invalid selection")
    if target in group:return list(range(count))
    rest=[i for i in range(count) if i not in group]
    # Drop on the target card: before it when moving up, after when moving down.
    position=rest.index(target)+(source<target)
    return rest[:position]+group+rest[position:]

def page_subset(count, selected, extract):
    """Standalone Python fallback for engine tests without a native host."""
    selected = set(selected)
    if any(i < 0 or i >= count for i in selected):
        raise IndexError("Invalid page")
    order = [i for i in range(count) if (i in selected) == extract]
    if not order:
        raise ValueError("Empty document")
    return order
