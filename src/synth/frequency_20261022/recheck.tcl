# Recheck a fixed routed circuit at a conservative operating period.
if {$argc != 3} {error "Usage: recheck.tcl source_run routed_checkpoint_name period_ns"}
set source_run [file normalize [lindex $argv 0]]
set checkpoint [lindex $argv 1]
set period [lindex $argv 2]
if {$checkpoint ni {routed.dcp routed_initial.dcp}} {error "Expected a routed checkpoint"}
if {![string is double -strict $period] || $period <= 0} {error "Invalid clock period"}
if {[file exists rtl_snapshot]} {error "Use a fresh output directory"}
set_param general.maxThreads 4
file copy [file join $source_run rtl_snapshot] rtl_snapshot
foreach name {inst.bin uinst.bin mem0.hex mem1.hex image.json} {
    file copy [file join $source_run $name] $name
}
open_checkpoint [file join $source_run $checkpoint]
create_clock -period $period -name core_clk [get_ports clk]
set_property HD.CLK_SRC BUFGCTRL_X0Y0 [get_ports clk]
report_clocks -file clocks_recheck.rpt
report_utilization -file utilization_route.rpt
report_utilization -hierarchical -file utilization_hier_route.rpt
report_timing_summary -file timing_route.rpt
report_timing -delay_type max -max_paths 30 -nworst 3 -input_pins -file critical_paths.rpt
report_drc -file drc_route.rpt
write_checkpoint -force routed.dcp
puts "V3_IMPLEMENTATION_COMPLETE part=xc7a200tfbg484-2 period=$period directive=FixedRouteRecheck A_ROWS=0 HASH_OUT_LUTRAM=1 MAC_USE_DSP=0"
puts "FREQUENCY_EXPERIMENT_COMPLETE FIXED_ROUTE_RECHECK=1 CLOCK_SOURCE=BUFGCTRL_X0Y0 SOURCE_RUN=$source_run SOURCE_CHECKPOINT=$checkpoint"
