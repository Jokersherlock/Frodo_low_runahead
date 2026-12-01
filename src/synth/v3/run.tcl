set script_dir [file dirname [file normalize [info script]]]
set repo [file normalize [file join $script_dir ../../..]]
set part [expr {$argc>0 ? [lindex $argv 0] : "xc7a200tfbg484-2"}]
set period [expr {$argc>1 ? [lindex $argv 1] : "10.0"}]
set directive [expr {$argc>2 ? [lindex $argv 2] : "Default"}]
set hash_out_lutram [expr {$argc>3 ? [lindex $argv 3] : 1}]
set mac_use_dsp [expr {$argc>4 ? [lindex $argv 4] : 0}]
if {$hash_out_lutram != 0 && $hash_out_lutram != 1} {error "HASH_OUT_LUTRAM must be 0 or 1"}
if {$mac_use_dsp != 0 && $mac_use_dsp != 1} {error "MAC_USE_DSP must be 0 or 1"}
set rtl [file join [pwd] rtl_snapshot]
if {[file exists $rtl]} {error "rtl_snapshot already exists; use a fresh run directory"}
file copy [file join $repo src/rtl/v3] $rtl
set sources [list [file join $rtl defines.vh]]
foreach directory [list $rtl [file join $rtl Control] [file join $rtl Macs] [file join $rtl Hash]] {
    set sources [concat $sources [lsort [glob [file join $directory *.v]]]]
}
read_verilog -sv $sources
set_property file_type {Verilog Header} [get_files *defines.vh]
set_property is_global_include true [get_files *defines.vh]
synth_design -top Frodo -part $part -mode out_of_context -flatten_hierarchy rebuilt -directive $directive -generic [list A_ROWS=0 HASH_OUT_LUTRAM=$hash_out_lutram MAC_USE_DSP=$mac_use_dsp]
create_clock -period $period -name core_clk [get_ports clk]
report_utilization -file utilization_synth.rpt
report_utilization -hierarchical -file utilization_hier_synth.rpt
report_timing_summary -file timing_synth.rpt
write_checkpoint -force synthesized.dcp
opt_design
place_design
route_design
report_utilization -file utilization_route.rpt
report_utilization -hierarchical -file utilization_hier_route.rpt
report_timing_summary -file timing_route.rpt
report_drc -file drc_route.rpt
write_checkpoint -force routed.dcp
puts "V3_IMPLEMENTATION_COMPLETE part=$part period=$period directive=$directive A_ROWS=0 HASH_OUT_LUTRAM=$hash_out_lutram MAC_USE_DSP=$mac_use_dsp"
