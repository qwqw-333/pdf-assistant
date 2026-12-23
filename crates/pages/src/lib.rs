use std::collections::BTreeSet;

pub fn moved_order(
    count: usize,
    source: usize,
    target: usize,
    selected: &[usize],
) -> Result<Vec<usize>, &'static str> {
    if source >= count || target >= count {
        return Err("Invalid page");
    }
    let group: BTreeSet<_> = if selected.contains(&source) {
        selected.iter().copied().collect()
    } else {
        BTreeSet::from([source])
    };
    if group.last().is_some_and(|&n| n >= count) {
        return Err("Invalid selection");
    }
    if group.contains(&target) {
        return Ok((0..count).collect());
    }
    let mut order = Vec::with_capacity(count);
    for i in 0..count {
        if group.contains(&i) {
            continue;
        }
        if i == target && source > target {
            order.extend(group.iter().copied())
        }
        order.push(i);
        if i == target && source < target {
            order.extend(group.iter().copied())
        }
    }
    Ok(order)
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn down() {
        assert_eq!(moved_order(5, 1, 4, &[3, 1, 3]).unwrap(), [0, 2, 4, 1, 3]);
    }
    #[test]
    fn up() {
        assert_eq!(moved_order(5, 4, 0, &[2, 4]).unwrap(), [2, 4, 0, 1, 3]);
    }
    #[test]
    fn ignored() {
        assert_eq!(moved_order(3, 0, 2, &[1]).unwrap(), [1, 2, 0]);
    }
    #[test]
    fn unchanged() {
        assert_eq!(moved_order(3, 0, 2, &[0, 2]).unwrap(), [0, 1, 2]);
    }
    #[test]
    fn invalid() {
        assert!(moved_order(0, 0, 0, &[]).is_err());
        assert!(moved_order(2, 0, 1, &[0, 2]).is_err());
    }
}

/// Original page order is independent of the order of mouse clicks.
pub fn page_subset(
    count: usize,
    selected: &[usize],
    extract: bool,
) -> Result<Vec<usize>, &'static str> {
    let set: BTreeSet<_> = selected.iter().copied().collect();
    if set.last().is_some_and(|&i| i >= count) {
        return Err("Invalid page");
    }
    let result: Vec<_> = (0..count).filter(|i| set.contains(i) == extract).collect();
    if result.is_empty() {
        return Err("Empty document");
    }
    Ok(result)
}
#[cfg(test)]
mod subset_tests {
    use super::*;
    #[test]
    fn extract_sorted() {
        assert_eq!(page_subset(5, &[4, 0, 4], true).unwrap(), [0, 4]);
    }
    #[test]
    fn keep_remaining() {
        assert_eq!(page_subset(5, &[3, 1], false).unwrap(), [0, 2, 4]);
    }
    #[test]
    fn reject_empty() {
        assert!(page_subset(2, &[0, 1], false).is_err());
        assert!(page_subset(5, &[], true).is_err());
    }
    #[test]
    fn reject_out_of_bounds() {
        assert!(page_subset(3, &[3], false).is_err());
    }
}
