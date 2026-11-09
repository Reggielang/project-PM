"""Shared three-width evidence capture for real browser interaction states."""
visual_cases = []

def capture_state(page, output, name):
    page.wait_for_function("""() => [...document.querySelectorAll('.ant-modal,.ant-popover')]
      .filter(e => e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden')
      .every(e => Number(getComputedStyle(e).opacity) === 1 && !/(?:-enter|-appear|-leave)(?:-|\\s|$)/.test(e.className))""")
    original = page.viewport_size
    for width in (1440, 1280, 768):
        page.set_viewport_size({"width": width, "height": 1000})
        page.screenshot(path=str(output / f"{name}-{width}.png"), full_page=True, animations="disabled")
    page.set_viewport_size(original)
    visual_cases.append(name)
