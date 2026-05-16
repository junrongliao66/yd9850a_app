#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
模拟YD9850A设备通信测试
模拟完整的测试流程：发送参数 -> 接收测量数据 -> 解析结果
"""

from yd9850_protocol import (
    build_set_mode_cmd,
    build_set_voltage_cmd,
    build_set_current_upper_cmd,
    build_set_current_lower_cmd,
    build_set_test_time_cmd,
    build_set_arc_level_cmd,
    build_set_resistance_upper_cmd,
    build_set_resistance_lower_cmd,
    build_set_complete_cmd,
    try_parse_measurement_frame,
    SortResult,
    ParamKind
)
import random
import time


def print_hex(data, label=""):
    """打印十六进制数据"""
    hex_str = ' '.join(f'{b:02X}' for b in data)
    print(f"{label}: {hex_str}")


def simulate_dc_withstand_test():
    """模拟直流耐压测试"""
    print("\n" + "=" * 70)
    print("【模拟直流耐压测试】")
    print("=" * 70)

    # 1. 设置测试参数
    print("\n[1] 设置测试参数:")

    # 设置模式：直流耐压
    cmd1 = build_set_mode_cmd(ParamKind.DC_WITHSTAND)
    print_hex(cmd1, "设置模式")

    # 设置电压：4000V
    cmd2 = build_set_voltage_cmd(ParamKind.DC_WITHSTAND, 4000, 0)
    print_hex(cmd2, "设置电压")

    # 设置电流上限：5.00mA
    cmd3 = build_set_current_upper_cmd(ParamKind.DC_WITHSTAND, 5.00, 2)
    print_hex(cmd3, "设置电流上限")

    # 设置电流下限：0.50mA
    cmd4 = build_set_current_lower_cmd(ParamKind.DC_WITHSTAND, 0.50, 2)
    print_hex(cmd4, "设置电流下限")

    # 设置测试时间：5秒
    cmd5 = build_set_test_time_cmd(ParamKind.DC_WITHSTAND, 5, 0)
    print_hex(cmd5, "设置测试时间")

    # 设置电弧等级：3级
    cmd6 = build_set_arc_level_cmd(ParamKind.DC_WITHSTAND, 3)
    print_hex(cmd6, "设置电弧等级")

    # 设置完成
    cmd7 = build_set_complete_cmd()
    print_hex(cmd7, "设置完成")

    # 2. 模拟设备返回测量数据
    print("\n[2] 模拟设备返回测量数据:")

    # 创建多个测试样本
    test_samples = [
        {
            "name": "正常样本1",
            "voltage": 4000.0,
            "current": 2.50,
            "time": 5.0,
            "result": SortResult.PASS_
        },
        {
            "name": "正常样本2",
            "voltage": 4000.0,
            "current": 3.20,
            "time": 5.0,
            "result": SortResult.PASS_
        },
        {
            "name": "电流超限样本",
            "voltage": 4000.0,
            "current": 5.80,
            "time": 5.0,
            "result": SortResult.I_UPPER_ALARM
        },
        {
            "name": "电流偏低样本",
            "voltage": 4000.0,
            "current": 0.30,
            "time": 5.0,
            "result": SortResult.I_LOWER_ALARM
        },
        {
            "name": "耐压崩溃样本",
            "voltage": 2800.0,
            "current": 18.50,
            "time": 2.8,
            "result": SortResult.BREAKDOWN
        },
        {
            "name": "电弧报警样本",
            "voltage": 4000.0,
            "current": 4.90,
            "time": 4.5,
            "result": SortResult.ARC_ALARM
        }
    ]

    results = []

    # 模拟接收每个样本的数据
    for i, sample in enumerate(test_samples, 1):
        print(f"\n--- 样本 {i}: {sample['name']} ---")

        # 构造测量数据帧
        frame = create_measurement_frame(
            main1_value=sample['voltage'],
            main1_decimal=0,
            main2_value=sample['current'],
            main2_decimal=2,
            buffer_time_value=sample['time'],
            buffer_time_decimal=0,
            sort_result=sample['result']
        )

        print_hex(frame, "接收数据")

        # 解析数据
        result = try_parse_measurement_frame(frame)
        if result:
            print(f"解析结果:")
            print(f"  测试电压: {result.main1.to_float():.1f} V")
            print(f"  测试电流: {result.main2.to_float():.2f} mA")
            print(f"  测试时间: {result.buffer_time.to_float():.1f} s")
            print(f"  分选结果: {result.sort_text} (0x{result.sort_result:02X})")

            # 记录结果
            is_passed = result.sort_result == SortResult.PASS_
            results.append({
                'name': sample['name'],
                'result': result.sort_result,
                'text': result.sort_text,
                'passed': is_passed
            })
        else:
            print("解析失败!")

        time.sleep(0.5)  # 模拟测试间隔

    return results


def simulate_insulation_test():
    """模拟绝缘电阻测试"""
    print("\n" + "=" * 70)
    print("【模拟绝缘电阻测试】")
    print("=" * 70)

    # 1. 设置测试参数
    print("\n[1] 设置测试参数:")

    # 设置模式：绝缘电阻
    cmd1 = build_set_mode_cmd(ParamKind.INSULATION)
    print_hex(cmd1, "设置模式")

    # 设置电压：500V
    cmd2 = build_set_voltage_cmd(ParamKind.INSULATION, 500, 0)
    print_hex(cmd2, "设置电压")

    # 设置电阻上限：1000MΩ
    cmd3 = build_set_resistance_upper_cmd(ParamKind.INSULATION, 1000, 0)
    print_hex(cmd3, "设置电阻上限")

    # 设置电阻下限：100MΩ
    cmd4 = build_set_resistance_lower_cmd(ParamKind.INSULATION, 100, 0)
    print_hex(cmd4, "设置电阻下限")

    # 设置测试时间：10秒
    cmd5 = build_set_test_time_cmd(ParamKind.INSULATION, 10, 0)
    print_hex(cmd5, "设置测试时间")

    # 设置完成
    cmd6 = build_set_complete_cmd()
    print_hex(cmd6, "设置完成")

    # 2. 模拟设备返回测量数据
    print("\n[2] 模拟设备返回测量数据:")

    test_samples = [
        {
            "name": "合格样本1",
            "voltage": 500.0,
            "resistance": 500.0,
            "time": 10.0,
            "result": SortResult.PASS_
        },
        {
            "name": "合格样本2",
            "voltage": 500.0,
            "resistance": 800.0,
            "time": 10.0,
            "result": SortResult.PASS_
        },
        {
            "name": "电阻偏低样本",
            "voltage": 500.0,
            "resistance": 50.0,
            "time": 10.0,
            "result": SortResult.R_LOWER_ALARM
        },
        {
            "name": "电阻偏高样本",
            "voltage": 500.0,
            "resistance": 1200.0,
            "time": 10.0,
            "result": SortResult.R_UPPER_ALARM
        }
    ]

    results = []

    for i, sample in enumerate(test_samples, 1):
        print(f"\n--- 样本 {i}: {sample['name']} ---")

        # 构造测量数据帧
        frame = create_measurement_frame(
            main1_value=sample['voltage'],
            main1_decimal=0,
            main2_value=sample['resistance'],
            main2_decimal=0,
            buffer_time_value=sample['time'],
            buffer_time_decimal=0,
            sort_result=sample['result']
        )

        print_hex(frame, "接收数据")

        # 解析数据
        result = try_parse_measurement_frame(frame)
        if result:
            print(f"解析结果:")
            print(f"  测试电压: {result.main1.to_float():.1f} V")
            print(f"  绝缘电阻: {result.main2.to_float():.1f} MΩ")
            print(f"  测试时间: {result.buffer_time.to_float():.1f} s")
            print(f"  分选结果: {result.sort_text} (0x{result.sort_result:02X})")

            # 记录结果
            is_passed = result.sort_result == SortResult.PASS_
            results.append({
                'name': sample['name'],
                'result': result.sort_result,
                'text': result.sort_text,
                'passed': is_passed
            })
        else:
            print("解析失败!")

        time.sleep(0.5)

    return results


def create_measurement_frame(main1_value, main1_decimal, main2_value, main2_decimal,
                           buffer_time_value, buffer_time_decimal, sort_result):
    """创建测量数据帧"""
    def encode_digit_value(value, decimal_pos):
        scale = 10**decimal_pos
        raw = int(round(value * scale))
        d0 = (raw // 1000) % 10
        d1 = (raw // 100) % 10
        d2 = (raw // 10) % 10
        d3 = raw % 10
        return bytes([d0, d1, d2, d3, decimal_pos])

    frame = bytes([0xAB])
    frame += encode_digit_value(main1_value, main1_decimal)
    frame += encode_digit_value(main2_value, main2_decimal)
    frame += encode_digit_value(buffer_time_value, buffer_time_decimal)
    frame += bytes([sort_result])
    frame += bytes([0xAF])

    return frame


def print_statistics(all_results):
    """打印测试统计"""
    print("\n" + "=" * 70)
    print("【测试统计】")
    print("=" * 70)

    total = len(all_results)
    passed = sum(1 for r in all_results if r['passed'])
    failed = total - passed

    print(f"总测试次数: {total}")
    print(f"[通过]: {passed}")
    print(f"[失败]: {failed}")
    print(f"通过率: {passed/total*100:.1f}%")

    # 按结果类型统计
    result_types = {}
    for r in all_results:
        result_text = r['text']
        if result_text not in result_types:
            result_types[result_text] = 0
        result_types[result_text] += 1

    print("\n结果分布:")
    for result_type, count in result_types.items():
        print(f"  {result_type}: {count}")

    # 详细失败列表
    if failed > 0:
        print("\n[失败]样本列表:")
        for r in all_results:
            if not r['passed']:
                print(f"  - {r['name']}: {r['text']}")


def main():
    """主测试函数"""
    print("\n" + "=" * 70)
    print("YD9850A 设备通信模拟测试")
    print("=" * 70)

    all_results = []

    # 模拟直流耐压测试
    dc_results = simulate_dc_withstand_test()
    all_results.extend(dc_results)

    # 模拟绝缘电阻测试
    insulation_results = simulate_insulation_test()
    all_results.extend(insulation_results)

    # 打印统计信息
    print_statistics(all_results)

    print("\n" + "=" * 70)
    print("测试完成!")
    print("=" * 70)


if __name__ == '__main__':
    main()
