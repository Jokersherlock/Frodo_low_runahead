# Diagnostic partition: preserve boundaries, leave all selected results intact.
if {$argc != 3} {error "Arguments: isolated checkout, FPGA part, period in ns"}
set checkout [file normalize [lindex $argv 0]]
set part [lindex $argv 1]
set period [lindex $argv 2]
if {[file exists rtl_snapshot]} {error "Use a fresh output directory"}
set rtl [file join [pwd] rtl_snapshot]
file copy [file join $checkout src/rtl/v3] $rtl
set sources [list [file join $rtl defines.vh]]
foreach directory [list $rtl [file join $rtl Control] [file join $rtl Macs] [file join $rtl Hash]] {
    set sources [concat $sources [lsort [glob [file join $directory *.v]]]]
}
read_verilog -sv $sources
set_property file_type {Verilog Header} [get_files *defines.vh]
set_property is_global_include true [get_files *defines.vh]
synth_design -top Frodo -part $part -mode out_of_context -flatten_hierarchy none -directive AreaOptimized_high -generic {A_ROWS=0 HASH_OUT_LUTRAM=1 MAC_USE_DSP=0}
create_clock -period $period -name core_clk [get_ports clk]
report_utilization -file utilization_synth.rpt
report_utilization -hierarchical -file utilization_hier_synth.rpt
report_timing_summary -file timing_synth.rpt
write_checkpoint -force synthesized.dcp
puts "CONTROL_PARTITION_SYNTH_COMPLETE part=$part period=$period flatten_hierarchy=none"
opt_design
place_design
route_design
report_utilization -file utilization_route.rpt
report_utilization -hierarchical -file utilization_hier_route.rpt
report_timing_summary -file timing_route.rpt
report_drc -file drc_route.rpt
write_checkpoint -force routed.dcp
puts "CONTROL_PARTITION_COMPLETE part=$part period=$period flatten_hierarchy=none"
