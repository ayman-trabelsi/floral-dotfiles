package main

import "strings"

// Names resolve to generated Dark Floral SVGs; the launcher has no task marker.
func floralIndicatorName(appClass, focusedClass string, vertical bool) string {
	name := "running"
	if focusedClass != "" && strings.EqualFold(appClass, focusedClass) {
		name = "focused"
	}
	if vertical {
		name += "-vertical"
	}
	return name + ".svg"
}
