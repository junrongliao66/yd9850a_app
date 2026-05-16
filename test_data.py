#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
测试数据解析功能
模拟接收YD9850设备的测量数据包并解析
"""

from yd9850_protocol import try_parse_measurement_frame, DigitValue, SortResult
import struct


def create_test_frame(main1_value, main1_decimal, main2_value, main2_decimal,
                      buffer_time_value, buffer_time_decimal, sort_result):
    """
    创建测试数据帧
    格式: AB + 主参数1(5字节) + 主参数2(5字节) + 缓冲时间(5字节) + 分选结果(1字节) + AF
    """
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


def test_parse():
    """测试数据解析"""
    print("=" * 60)
    print("YD9850A 数据解析测试")
    print("=" * 60)

    # 测试用例1: 测试通过
    print("\n【测试用例1】测试通过")
    frame1 = create_test_frame(
        main1_value=4000, main1_decimal=0,      # 电压: 4000V
        main2_value=5.00, main2_decimal=2,      # 电流: 5.00mA
        buffer_time_value=5, buffer_time_decimal=0,  # 时间: 5秒
        sort_result=SortResult.PASS_
    )
    result1 = try_parse_measurement_frame(frame1)
    if result1:
        print(f"  主参数1: {result1.main1.to_float()}")
        print(f"  主参数2: {result1.main2.to_float()}")
        print(f"  缓冲时间: {result1.buffer_time.to_float()}")
        print(f"  分选结果: {result1.sort_text} (0x{result1.sort_result:02X})")
    else:
        print("  解析失败!")

    # 测试用例2: 耐压崩溃
    print("\n【测试用例2】耐压崩溃")
    frame2 = create_test_frame(
        main1_value=2500, main1_decimal=0,      # 电压: 2500V（崩溃时的电压）
        main2_value=15.50, main2_decimal=2,     # 电流: 15.50mA（超过上限）
        buffer_time_value=3, buffer_time_decimal=0,  # 时间: 3秒
        sort_result=SortResult.BREAKDOWN
    )
    result2 = try_parse_measurement_frame(frame2)
    if result2:
        print(f"  主参数1: {result2.main1.to_float()}")
        print(f"  主参数2: {result2.main2.to_float()}")
        print(f"  缓冲时间: {result2.buffer_time.to_float()}")
        print(f"  分选结果: {result2.sort_text} (0x{result2.sort_result:02X})")
    else:
        print("  解析失败!")

    # 测试用例3: 电流上限报警
    print("\n【测试用例3】电流上限报警")
    frame3 = create_test_frame(
        main1_value=4000, main1_decimal=0,      # 电压: 4000V
        main2_value=6.20, main2_decimal=2,      # 电流: 6.20mA（超过上限5mA）
        buffer_time_value=5, buffer_time_decimal=0,  # 时间: 5秒
        sort_result=SortResult.I_UPPER_ALARM
    )
    result3 = try_parse_measurement_frame(frame3)
    if result3:
        print(f"  主参数1: {result3.main1.to_float()}")
        print(f"  主参数2: {result3.main2.to_float()}")
        print(f"  缓冲时间: {result3.buffer_time.to_float()}")
        print(f"  分选结果: {result3.sort_text} (0x{result3.sort_result:02X})")
    else:
        print("  解析失败!")

    # 测试用例4: 绝缘电阻测试 - 电阻下限报警
    print("\n【测试用例4】绝缘电阻测试 - 电阻下限报警")
    frame4 = create_test_frame(
        main1_value=500, main1_decimal=0,       # 电压: 500V
        main2_value=0.5, main2_decimal=1,       # 电阻: 0.5MΩ（低于下限）
        buffer_time_value=10, buffer_time_decimal=0,  # 时间: 10秒
        sort_result=SortResult.R_LOWER_ALARM
    )
    result4 = try_parse_measurement_frame(frame4)
    if result4:
        print(f"  主参数1: {result4.main1.to_float()}")
        print(f"  主参数2: {result4.main2.to_float()}")
        print(f"  缓冲时间: {result4.buffer_time.to_float()}")
        print(f"  分选结果: {result4.sort_text} (0x{result4.sort_result:02X})")
    else:
        print("  解析失败!")

    # 测试用例5: 电弧测试报警
    print("\n【测试用例5】电弧测试报警")
    frame5 = create_test_frame(
        main1_value=4000, main1_decimal=0,      # 电压: 4000V
        main2_value=4.80, main2_decimal=2,      # 电流: 4.80mA
        buffer_time_value=4, buffer_time_decimal=0,  # 时间: 4秒
        sort_result=SortResult.ARC_ALARM
    )
    result5 = try_parse_measurement_frame(frame5)
    if result5:
        print(f"  主参数1: {result5.main1.to_float()}")
        print(f"  主参数2: {result5.main2.to_float()}")
        print(f"  缓冲时间: {result5.buffer_time.to_float()}")
        print(f"  分选结果: {result5.sort_text} (0x{result5.sort_result:02X})")
    else:
        print("  解析失败!")

    print("\n" + "=" * 60)
    print("测试完成!")
    print("=" * 60)


if __name__ == '__main__':
    test_parse()
