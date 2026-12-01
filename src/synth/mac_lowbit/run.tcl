set script_dir [file dirname [file normalize [info script]]]
set repo [file normalize [file join $script_dir ../../..]]
set variant [expr {$argc > 0 ? [lindex $argv 0] : "shared"}]
set scope [expr {$argc > 1 ? [lindex $argv 1] : "mac"}]
set part [expr {$argc > 2 ? [lindex $argv 2] : "xc7a200tfbg484-2"}]
set period [expr {$argc > 3 ? [lindex $argv 3] : "10.0"}]
if {$variant ni {shared separate dsp}} {error "Unknown MAC variant"}
if {$scope ni {core mac bench}} {error "Scope must be core, mac or bench"}
set snapshot [file join $repo build/mac_lowbit/snapshots $variant src/rtl/v3]
if {![file exists $snapshot]} {error "Run src/sim/mac_lowbit/run.py prepare first"}
set rtl [file join [pwd] rtl_snapshot]
if {[file exists $rtl]} {error "Use a fresh output directory"}
file copy $snapshot $rtl
set sources [list [file join $rtl defines.vh]]
if {$scope eq "core"} {
    foreach directory [list $rtl [file join $rtl Control] [file join $rtl Macs] [file join $rtl Hash]] {
        set sources [concat $sources [lsort [glob [file join $directory *.v]]]]
    }
    foreach source [glob [file join $repo build/mac_lowbit/images *]] {
        if {![file isdirectory $source]} {file copy $source [pwd]}
    }
    set top Frodo
    set generics [list A_ROWS=0 HASH_OUT_LUTRAM=0]
} else {
    lappend sources [file join $rtl Macs/Macs.v] [file join $rtl Macs/PE_Simple.v]
    set top Macs
    set generics [list]
    if {$scope eq "bench"} {
        lappend sources [file join $script_dir MacsBench.v]
        set top MacsBench
    }
}
read_verilog -sv $sources
set_property file_type {Verilog Header} [get_files *defines.vh]
set_property is_global_include true [get_files *defines.vh]
synth_design -top $top -part $part -mode out_of_context -flatten_hierarchy rebuilt -directive Default -generic $generics
create_clock -period $period -name core_clk [get_ports clk]
if {$scope eq "mac"} {
    set data_inputs [get_ports -filter {DIRECTION == IN && NAME != clk && NAME != rstn}]
    set_input_delay -clock core_clk 0 $data_inputs
    set_output_delay -clock core_clk 0 [all_outputs]
    set_false_path -from [get_ports rstn]
} elseif {$scope eq "bench"} {
    set_false_path -from [get_ports -filter {DIRECTION == IN && NAME != clk}]
    set_false_path -to [all_outputs]
}
report_utilization -file utilization_synth.rpt
report_utilization -hierarchical -file utilization_hier_synth.rpt
write_checkpoint -force synthesized.dcp
opt_design
place_design
route_design
report_utilization -file utilization_route.rpt
report_utilization -hierarchical -file utilization_hier_route.rpt
report_timing_summary -file timing_route.rpt
report_timing -max_paths 10 -file paths_route.rpt
report_drc -file drc_route.rpt
write_checkpoint -force routed.dcp
set dsps [get_cells -hier -filter {REF_NAME =~ DSP48*}]
set carries [get_cells -hier -filter {REF_NAME =~ CARRY*}]
puts "LOWBIT_IMPLEMENTATION_COMPLETE variant=$variant scope=$scope part=$part period=$period DSP=[llength $dsps] CARRY=[llength $carries]"
