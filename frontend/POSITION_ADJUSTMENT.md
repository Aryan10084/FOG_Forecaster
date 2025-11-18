# Adjusting Unit Indicator Positions

The unit indicators (circles with numbers) are overlaid on your body image. You may need to adjust their positions to match your specific image.

## How to Adjust Positions

Open `frontend/index.html` and find the SVG section with unit indicators. Adjust the `cx` (horizontal) and `cy` (vertical) values:

```html
<!-- Example: Waist unit (5) -->
<circle id="unit-5" cx="200" cy="170" r="20" ... />
```

### Coordinate System
- `cx`: Horizontal position (0-400, where 200 is center)
- `cy`: Vertical position (0-600, where 0 is top)
- `r`: Radius of the circle (default: 18-20)

### Current Positions (Default)

| Unit | ID | cx | cy | Body Part |
|------|----|----|----|-----------| 
| Waist | 5 | 200 | 170 | Center waist |
| Left Thigh | 3 | 165 | 280 | Left thigh |
| Right Thigh | 4 | 235 | 280 | Right thigh |
| Left Calf | 1 | 165 | 420 | Left calf |
| Right Calf | 2 | 235 | 420 | Right calf |

## Adjustment Tips

1. **View in browser** - Open `http://localhost:8000` to see current positions
2. **Use browser DevTools** - Right-click → Inspect → Edit SVG values live
3. **Adjust incrementally** - Change by 10-20 pixels at a time
4. **Test symmetry** - Left and right units should be symmetric around cx=200

## Quick Adjustment Guide

### If indicators are too high/low:
- Increase `cy` to move down
- Decrease `cy` to move up

### If indicators are too left/right:
- Increase `cx` to move right
- Decrease `cx` to move left

### If indicators are too close together:
- Increase the difference between left (165) and right (235) values
- Example: Change to 150 and 250 for wider spacing

### If indicators are too far apart:
- Decrease the difference between left and right values
- Example: Change to 180 and 220 for closer spacing

## Example Adjustments

### For a taller person image:
```html
<!-- Spread units more vertically -->
<circle id="unit-5" cx="200" cy="150" ... />  <!-- Waist higher -->
<circle id="unit-3" cx="165" cy="300" ... />  <!-- Thighs lower -->
<circle id="unit-1" cx="165" cy="480" ... />  <!-- Calves much lower -->
```

### For a wider person image:
```html
<!-- Spread units more horizontally -->
<circle id="unit-3" cx="150" cy="280" ... />  <!-- Left thigh more left -->
<circle id="unit-4" cx="250" cy="280" ... />  <!-- Right thigh more right -->
```

### For a smaller image:
```html
<!-- Bring units closer together -->
<circle id="unit-3" cx="180" cy="280" ... />  <!-- Left closer to center -->
<circle id="unit-4" cx="220" cy="280" ... />  <!-- Right closer to center -->
```

## Testing Your Adjustments

1. Save `index.html`
2. Refresh browser (F5)
3. Check if circles align with body parts in image
4. Repeat until satisfied

## Visual Alignment Checklist

- [ ] Waist unit (5) is at waist/trunk level
- [ ] Thigh units (3, 4) are on upper legs
- [ ] Calf units (1, 2) are on lower legs
- [ ] Left and right units are symmetric
- [ ] All units are clearly visible
- [ ] Units don't overlap with each other
- [ ] Units are centered on their body parts

## Advanced: Responsive Positioning

If your image scales differently on various screens, you might need to use percentage-based positioning. This requires more advanced CSS/JavaScript, but the current fixed positioning should work for most cases.

## Need Help?

If you're having trouble positioning the indicators:
1. Take a screenshot of your image.png
2. Note where you want each unit to appear
3. Adjust the coordinates incrementally
4. Test in browser after each change
