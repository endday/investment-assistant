#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Fund Picker - 打分模块
读取已保存的Excel数据，计算综合得分
不调用API，可反复使用不同的打分公式
"""

import argparse
import sys
import io
from pathlib import Path
from datetime import datetime
from glob import glob

# 修复 Windows 控制台编码问题
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

import pandas as pd
from openpyxl import load_workbook


class FundScorer:
    """基金打分器 - 只负责打分，不调用API"""

    def __init__(self, weights=None):
        """
        初始化打分器

        Args:
            weights: 自定义权重字典，例如：
                {
                    '近1年收益率': 0.15,
                    '近3年收益率': 0.20,
                    '近5年收益率': 0.15,
                    '成立来收益率': 0.05,
                    '近1年夏普比率': 0.10,
                    '近3年夏普比率': 0.10,
                    '近5年夏普比率': 0.05,
                    '近1年最大回撤': 0.08,
                    '近3年最大回撤': 0.10,
                    '近5年最大回撤': 0.07,
                    '同类排名百分位': 0.15,
                }
        """
        if weights is None:
            # 默认权重
            self.weights = {
                # 收益权重：40%
                '近1年收益率': 0.12,
                '近3年收益率': 0.15,
                '近5年收益率': 0.10,
                '成立来收益率': 0.03,
                # 夏普比率权重：20%
                '近1年夏普比率': 0.06,
                '近3年夏普比率': 0.08,
                '近5年夏普比率': 0.06,
                # 最大回撤权重：25%（越小越好）
                '近1年最大回撤': 0.08,
                '近3年最大回撤': 0.10,
                '近5年最大回撤': 0.07,
                # 同类排名权重：15%（越小越好）
                '同类排名百分位': 0.15,
            }
        else:
            self.weights = weights

    def load_data(self, filename):
        """从Excel加载数据"""
        print(f"正在读取: {filename}")
        try:
            df = pd.read_excel(filename)
            print(f"成功读取 {len(df)} 只基金，{len(df.columns)} 列")
            return df
        except Exception as e:
            print(f"读取失败: {e}")
            return pd.DataFrame()

    def normalize(self, series, reverse=False):
        """
        标准化到0-100分

        Args:
            series: 数据列
            reverse: 是否反向（越小越好）
        """
        series = pd.to_numeric(series, errors='coerce')
        min_val = series.min()
        max_val = series.max()

        if pd.isna(min_val) or pd.isna(max_val) or max_val == min_val:
            return pd.Series([50] * len(series), index=series.index)

        if reverse:
            return 100 * (1 - (series - min_val) / (max_val - min_val))
        return 100 * (series - min_val) / (max_val - min_val)

    def parse_scale(self, scale_str):
        """解析规模字符串（如 "29.37亿"）为数字"""
        if pd.isna(scale_str):
            return None
        if isinstance(scale_str, str):
            # 提取数字部分
            import re
            match = re.search(r'([\d.]+)', scale_str)
            if match:
                return float(match.group(1))
        return scale_str

    def calculate_score(self, df):
        """
        计算综合得分
        使用当前权重配置
        """
        df = df.copy()
        scores = pd.DataFrame(index=df.index)
        used_weights = 0

        print("\n使用权重配置:")
        for col, weight in self.weights.items():
            if col in df.columns:
                print(f"  {col}: {weight:.0%}")

        # === 收益得分 ===
        for period in ['近1年', '近3年', '近5年', '成立来']:
            col = f'{period}收益率'
            if col in df.columns:
                valid_data = pd.to_numeric(df[col], errors='coerce').dropna()
                if len(valid_data) > 0:
                    scores[col] = self.normalize(df[col])

        # === 夏普比率得分（越高越好）===
        for period in ['近1年', '近3年', '近5年']:
            col = f'{period}夏普比率'
            if col in df.columns:
                valid_data = pd.to_numeric(df[col], errors='coerce').dropna()
                if len(valid_data) > 0:
                    scores[col] = self.normalize(df[col])

        # === 最大回撤得分（越小越好）===
        for period in ['近1年', '近3年', '近5年']:
            col = f'{period}最大回撤'
            if col in df.columns:
                valid_data = pd.to_numeric(df[col], errors='coerce').dropna()
                if len(valid_data) > 0:
                    scores[f'{period}回撤得分'] = self.normalize(df[col], reverse=True)

        # === 同类排名得分（越小越好）===
        if '同类排名百分位' in df.columns:
            valid_data = pd.to_numeric(df['同类排名百分位'], errors='coerce').dropna()
            if len(valid_data) > 0:
                scores['同类排名得分'] = self.normalize(df['同类排名百分位'], reverse=True)

        # === 计算综合得分 ===
        total_score = pd.Series([0.0] * len(df), index=df.index)

        for col, weight in self.weights.items():
            if col in scores.columns:
                total_score += scores[col] * weight
                used_weights += weight

        if used_weights > 0:
            df['综合得分'] = (total_score / used_weights * 100).round(2)

        return df

    def screen(self, df, conditions):
        """
        筛选基金

        Args:
            conditions: 筛选条件字典，例如：
                {
                    '近1年收益率_min': 10,
                    '近3年最大回撤_max': 30,
                    '同类排名百分位_max': 50,
                    '基金规模_min': 10,  # 规模大于10亿
                }
        """
        print(f"\n开始筛选基金...")
        print(f"原始数据: {len(df)} 只")

        filtered = df.copy()

        for col, value in conditions.items():
            if col.endswith('_min') and col[:-4] in filtered.columns:
                col_name = col[:-4]
                # 处理基金规模
                if col_name == '基金规模':
                    filtered['规模数值'] = filtered['基金规模'].apply(self.parse_scale)
                    numeric_col = filtered['规模数值']
                    filtered = filtered[numeric_col >= value]
                    print(f"  {col_name} >= {value}亿: 剩余 {len(filtered)} 只")
                else:
                    numeric_col = pd.to_numeric(filtered[col_name], errors='coerce')
                    filtered = filtered[numeric_col >= value]
                    print(f"  {col_name} >= {value}: 剩余 {len(filtered)} 只")

            elif col.endswith('_max') and col[:-4] in filtered.columns:
                col_name = col[:-4]
                # 处理基金规模
                if col_name == '基金规模':
                    filtered['规模数值'] = filtered['基金规模'].apply(self.parse_scale)
                    numeric_col = filtered['规模数值']
                    filtered = filtered[numeric_col <= value]
                    print(f"  {col_name} <= {value}亿: 剩余 {len(filtered)} 只")
                else:
                    numeric_col = pd.to_numeric(filtered[col_name], errors='coerce')
                    filtered = filtered[numeric_col <= value]
                    print(f"  {col_name} <= {value}: 剩余 {len(filtered)} 只")

        print(f"\n✅ 筛选完成，剩余 {len(filtered)} 只基金")
        return filtered

    def save_to_excel(self, df, filename, show_top=20):
        """保存打分结果到Excel"""
        from openpyxl import Workbook
        from openpyxl.utils.dataframe import dataframe_to_rows
        from openpyxl.styles import PatternFill, Font, Alignment

        Path(filename).parent.mkdir(exist_ok=True)

        # 确保基金代码列为字符串格式
        if '基金代码' in df.columns:
            df = df.copy()
            df['基金代码'] = df['基金代码'].astype(str).str.zfill(6)

        wb = Workbook()
        ws = wb.active

        # 写入数据
        for r_idx, row in enumerate(dataframe_to_rows(df, index=False, header=True), 1):
            for c_idx, value in enumerate(row, 1):
                cell = ws.cell(row=r_idx, column=c_idx, value=value)
                # 设置基金代码列为文本格式
                if r_idx == 1 or (c_idx == 1 and '基金代码' in df.columns):
                    cell.number_format = '@'
                # 表头样式
                if r_idx == 1:
                    cell.font = Font(bold=True)
                    cell.fill = PatternFill(start_color="CCE5FF", end_color="CCE5FF", fill_type="solid")
                    cell.alignment = Alignment(horizontal="center")
                # 高亮前N名
                if r_idx > 1 and r_idx <= show_top + 1 and '综合得分' in df.columns:
                    # 按得分排序后前N名
                    top_scores = df.nlargest(show_top, '综合得分')['综合得分']
                    if cell.value in top_scores.values:
                        cell.fill = PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid")

        wb.save(filename)
        print(f"已保存到: {filename}")


def main():
    parser = argparse.ArgumentParser(
        description='Fund Picker - 基金打分工具（不调用API）',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用示例:
  # 对最新的数据文件进行打分（默认权重）
  python score.py

  # 指定数据文件
  python score.py --file data/全部基金原始数据_20260205.xlsx

  # 打分并筛选
  python score.py --file data/全部基金原始数据_20260205.xlsx --screen

  # 只筛选不打分
  python score.py --file data/全部基金原始数据_20260205.xlsx --screen-only

  # 自定义权重
  python score.py --file data/全部基金原始数据_20260205.xlsx --custom-weights

  查看当前权重配置:
  python score.py --show-weights
        """
    )

    parser.add_argument('--file', '-f', type=str,
                        help='原始数据Excel文件路径')

    parser.add_argument('--screen', action='store_true',
                        help='打分后进行筛选')

    parser.add_argument('--screen-only', action='store_true',
                        help='只筛选不打分')

    parser.add_argument('--show-weights', action='store_true',
                        help='显示当前权重配置')

    parser.add_argument('--custom-weights', action='store_true',
                        help='使用自定义权重（会提示输入）')

    parser.add_argument('--top', type=int, default=20,
                        help='筛选后显示前N名（默认20）')

    args = parser.parse_args()

    # 显示权重
    if args.show_weights:
        scorer = FundScorer()
        print("\n当前权重配置:")
        print("=" * 50)
        for col, weight in scorer.weights.items():
            print(f"  {col}: {weight:.0%}")
        print("=" * 50)
        return

    # 查找最新的数据文件
    if not args.file:
        files = glob('data/*原始数据*.xlsx')
        if files:
            args.file = max(files, key=lambda x: Path(x).stat().st_mtime)
            print(f"自动选择最新文件: {args.file}")
        else:
            print("❌ 找不到数据文件，请使用 --file 指定")
            parser.print_help()
            return

    # 加载数据
    scorer = FundScorer()
    df = scorer.load_data(args.file)

    if len(df) == 0:
        return

    # 只筛选不打分
    if args.screen_only:
        conditions = {
            '近1年收益率_min': 0,
            '近3年收益率_min': 5,
            '近5年收益率_min': 10,
            '近3年最大回撤_max': 50,
            '同类排名百分位_max': 80,
            '基金规模_min': 1,
        }
        filtered = scorer.screen(df, conditions)

        # 按成立来收益率排序
        if '成立来收益率' in filtered.columns:
            filtered = filtered.sort_values('成立来收益率', ascending=False)

        output = args.file.replace('原始数据', '筛选结果')
        scorer.save_to_excel(filtered.head(args.top), output)

        display_cols = ['基金代码', '基金简称', '基金规模', '近1年收益率', '近3年收益率',
                       '近5年收益率', '成立来收益率']
        available_cols = [col for col in display_cols if col in filtered.columns]
        print(f"\n前{min(args.top, len(filtered))}名:")
        print(filtered[available_cols].head(args.top).to_string(index=False))
        print(f"\n✅ 已保存到: {output}")
        return

    # 打分
    print("\n正在计算综合得分...")
    df = scorer.calculate_score(df)

    # 按得分排序
    df = df.sort_values('综合得分', ascending=False)

    # 筛选
    if args.screen:
        conditions = {
            '近1年收益率_min': 0,
            '近3年收益率_min': 5,
            '近5年收益率_min': 10,
            '近3年最大回撤_max': 50,
            '同类排名百分位_max': 80,
            '基金规模_min': 1,
        }
        df = scorer.screen(df, conditions)
        df = df.sort_values('综合得分', ascending=False)

    # 保存结果
    output = args.file.replace('原始数据', '打分结果')
    scorer.save_to_excel(df, output, show_top=args.top)

    # 显示结果
    display_cols = ['基金代码', '基金简称', '基金规模', '近1年收益率', '近3年收益率',
                   '近5年收益率', '成立来收益率', '近3年夏普比率',
                   '近3年最大回撤', '综合得分']
    available_cols = [col for col in display_cols if col in df.columns]
    print(f"\n🏆 TOP {min(args.top, len(df))} 基金（按综合得分）:")
    print(df[available_cols].head(args.top).to_string(index=False))

    print(f"\n✅ 已保存到: {output}")


if __name__ == '__main__':
    main()
