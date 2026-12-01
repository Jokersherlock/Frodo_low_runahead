# Rebuild a frozen, functionally checked core with pre-synthesis timing constraints.
if {$argc < 2 || $argc > 3} {
    error "Usage: run.tcl frozen_run period_ns ?synthesis_directive?"
}
set frozen_run [file normalize [lindex $argv 0]]
set period [lindex $argv 1]
set directive [expr {$argc > 2 ? [lindex $argv 2] : "Default"}]
set part xc7a200tfbg484-2
if {![string is double -strict $period] || $period <= 0} {error "Invalid clock period"}
if {[file exists rtl_snapshot]} {error "Use a fresh output directory"}
set_param general.maxThreads 4

file copy [file join $frozen_run rtl_snapshot] rtl_snapshot
foreach name {inst.bin uinst.bin mem0.hex mem1.hex image.json} {
    file copy [file join $frozen_run $name] $name
}
set rtl [file normalize rtl_snapshot]
set sources [list [file join $rtl defines.vh]]
foreach directory [list $rtl [file join $rtl Control] [file join $rtl Macs] [file join $rtl Hash]] {
    set sources [concat $sources [lsort [glob [file join $directory *.v]]]]
}
read_verilog -sv $sources
set_property file_type {Verilog Header} [get_files *defines.vh]
set_property is_global_include true [get_files *defines.vh]

set xdc [open core_clock.xdc w]
puts $xdc [format {create_clock -period %.6f -name core_clk [get_ports clk]} $period]
puts $xdc {set_property HD.CLK_SRC BUFGCTRL_X0Y0 [get_ports clk]}
close $xdc
read_xdc core_clock.xdc
synth_design -top Frodo -part $part -mode out_of_context -flatten_hierarchy rebuilt \
    -directive $directive -generic {A_ROWS=0 HASH_OUT_LUTRAM=1 MAC_USE_DSP=0}
if {[llength [get_clocks core_clk]] != 1} {error "Missing synthesis clock constraint"}
if {abs([get_property PERIOD [get_clocks core_clk]] - $period) > 0.00001} {
    error "Synthesis clock period mismatch"
}
report_clocks -file clocks_synth.rpt
report_utilization -file utilization_synth.rpt
report_timing_summary -file timing_synth.rpt
write_checkpoint -force synthesized.dcp

opt_design -directive Explore
place_design -directive Explore
phys_opt_design -directive AggressiveExplore
route_design -directive Explore
report_timing_summary -file timing_route_initial.rpt
report_utilization -file utilization_route_initial.rpt
report_utilization -hierarchical -file utilization_hier_route_initial.rpt
report_timing -delay_type max -max_paths 30 -nworst 3 -input_pins -file critical_paths_initial.rpt
write_checkpoint -force routed_initial.dcp

phys_opt_design -directive AggressiveExplore
route_design -directive Explore
report_utilization -file utilization_route.rpt
report_utilization -hierarchical -file utilization_hier_route.rpt
report_timing_summary -file timing_route.rpt
report_timing -delay_type max -max_paths 30 -nworst 3 -input_pins -file critical_paths.rpt
report_drc -file drc_route.rpt
write_checkpoint -force routed.dcp
puts "V3_IMPLEMENTATION_COMPLETE part=$part period=$period directive=$directive A_ROWS=0 HASH_OUT_LUTRAM=1 MAC_USE_DSP=0 POST_ROUTE_PHYSOPT=AggressiveExplore"
puts "FREQUENCY_EXPERIMENT_COMPLETE PRE_SYNTH_CLOCK=1 CLOCK_SOURCE=BUFGCTRL_X0Y0 FROZEN_RUN=$frozen_run"
