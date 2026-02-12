#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Fund API - 基金数据接口封装
获取完整基金数据用于对比分析
包含1年、3年、5年、成立以来四个维度的完整指标
"""

import akshare as ak
import pandas as pd
from pathlib import Path
from datetime import datetime
import time


class FundAPI:
    """基金数据 API - 完整版（多维度）"""

    def get_all_funds(self):
        """获取所有开放式基金基本信息"""
        print("正在获取基金列表...")
        try:
            funds = ak.fund_name_em()
            print(f"成功获取 {len(funds)} 只基金")
            return funds
        except Exception as e:
            print(f"获取失败: {e}")
            return pd.DataFrame()

    def get_fund_rank_data(self, symbol="全部"):
        """
        获取基金排行数据（包含各期收益率）
        symbol: 全部/股票型/混合型/债券型/指数型/QDII/FOF
        """
        print(f"正在获取{symbol}基金排行数据...")
        try:
            rank = ak.fund_open_fund_rank_em(symbol=symbol)
            print(f"成功获取 {len(rank)} 只基金排行数据")
            return rank
        except Exception as e:
            print(f"获取排行数据失败: {e}")
            return pd.DataFrame()

    def get_fund_analysis(self, fund_code):
        """
        获取单只基金数据分析（雪球）
        返回不同周期的：较同类风险收益比、较同类抗风险波动、年化波动率、年化夏普比率、最大回撤
        周期包括：近1年、近3年、近5年
        """
        try:
            analysis = ak.fund_individual_analysis_xq(symbol=fund_code)
            return analysis
        except Exception as e:
            return pd.DataFrame()

    def get_fund_achievement(self, fund_code):
        """
        获取基金业绩详情（雪球）
        返回不同周期的：区间收益、最大回撤、同类排名
        """
        try:
            achievement = ak.fund_individual_achievement_xq(symbol=fund_code)
            return achievement
        except Exception as e:
            return pd.DataFrame()

    def get_fund_rank_percentile(self, fund_code):
        """获取同类排名百分比（东财）"""
        try:
            percentile = ak.fund_open_fund_info_em(
                symbol=fund_code, indicator="同类排名百分比"
            )
            if len(percentile) > 0:
                # 获取最新的排名数据
                return percentile.iloc[-1:].to_dict('records')[0]
            return {}
        except Exception as e:
            return {}

    def get_fund_basic_info(self, fund_code):
        """获取基金基本信息（雪球）"""
        try:
            info = ak.fund_individual_basic_info_xq(symbol=fund_code)
            return dict(zip(info['item'], info['value']))
        except Exception as e:
            return {}

    def get_comprehensive_fund_data(self, fund_type="全部", limit=100):
        """
        获取完整基金数据用于对比分析
        包含1年、3年、5年、成立以来四个维度的完整指标

        Args:
            fund_type: 基金类型 全部/股票型/混合型/债券型/指数型
            limit: 获取数量

        Returns:
            DataFrame: 完整的基金数据
        """
        print(f"{'='*60}")
        print(f"开始获取 {fund_type} 基金完整数据...")
        print(f"(包含1年/3年/5年/成立以来四维度指标)")
        print(f"{'='*60}")

        # 1. 获取排行数据（包含收益率）
        rank_df = self.get_fund_rank_data(fund_type)
        if len(rank_df) == 0:
            return pd.DataFrame()

        # 限制数量
        rank_df = rank_df.head(limit)
        print(f"\n处理前 {len(rank_df)} 只基金的详细数据...")

        # 2. 准备详细数据列表
        detailed_data = []

        # 3. 逐个获取基金的详细数据
        for idx, row in rank_df.iterrows():
            fund_code = row['基金代码']
            fund_name = row['基金简称']

            print(f"[{idx+1}/{len(rank_df)}] 获取 {fund_code} - {fund_name} 的详细数据...")

            fund_info = {
                '基金代码': fund_code,
                '基金简称': fund_name,
            }

            # === 收益率数据（从排行数据中获取）===
            fund_info['近1周'] = row.get('近1周', None)
            fund_info['近1月'] = row.get('近1月', None)
            fund_info['近3月'] = row.get('近3月', None)
            fund_info['近6月'] = row.get('近6月', None)
            fund_info['近1年收益率'] = row.get('近1年', None)
            fund_info['近2年收益率'] = row.get('近2年', None)
            fund_info['近3年收益率'] = row.get('近3年', None)
            fund_info['今年来收益率'] = row.get('今年来', None)
            fund_info['成立来收益率'] = row.get('成立来', None)
            fund_info['手续费'] = row.get('手续费', None)
            fund_info['单位净值'] = row.get('单位净值', None)

            # === 获取各周期的风险指标和同类排名（雪球）===
            try:
                analysis = self.get_fund_analysis(fund_code)
                if len(analysis) > 0:
                    # 提取各周期数据
                    for period in ['近1年', '近3年', '近5年']:
                        period_data = analysis[analysis['周期'] == period]
                        if len(period_data) > 0:
                            row_data = period_data.iloc[0]
                            fund_info[f'{period}最大回撤'] = row_data.get('最大回撤', None)
                            fund_info[f'{period}波动率'] = row_data.get('年化波动率', None)
                            fund_info[f'{period}夏普比率'] = row_data.get('年化夏普比率', None)
                            fund_info[f'{period}较同类风险收益比'] = row_data.get('较同类风险收益比', None)
                            fund_info[f'{period}较同类抗风险波动'] = row_data.get('较同类抗风险波动', None)
            except Exception as e:
                pass

            # === 获取业绩详情（包含同类排名）===
            try:
                achievement = self.get_fund_achievement(fund_code)
                if len(achievement) > 0:
                    # 提取各周期的同类排名
                    for _, ach_row in achievement.iterrows():
                        period = ach_row.get('周期', '')
                        if '近1年' in period:
                            fund_info['近1年同类排名'] = ach_row.get('周期收益同类排名', None)
                        elif '近3年' in period:
                            fund_info['近3年同类排名'] = ach_row.get('周期收益同类排名', None)
                        elif '近5年' in period:
                            fund_info['近5年同类排名'] = ach_row.get('周期收益同类排名', None)
                        elif '成立以来' in period:
                            fund_info['成立来同类排名'] = ach_row.get('周期收益同类排名', None)
            except Exception as e:
                pass

            # === 获取同类排名百分位（东财）===
            try:
                percentile = self.get_fund_rank_percentile(fund_code)
                if percentile:
                    fund_info['同类排名百分位'] = percentile.get('同类型排名-每日近3月收益排名百分比', None)
            except Exception as e:
                pass

            # === 获取基金基本信息（规模、经理等）===
            try:
                basic_info = self.get_fund_basic_info(fund_code)
                if basic_info:
                    fund_info['基金规模'] = basic_info.get('最新规模', None)
                    fund_info['基金经理'] = basic_info.get('基金经理', None)
                    fund_info['基金公司'] = basic_info.get('基金公司', None)
                    fund_info['成立日期'] = basic_info.get('成立时间', None)
            except Exception as e:
                pass

            detailed_data.append(fund_info)

            # 避免请求过快
            time.sleep(0.3)

        # 4. 转换为DataFrame
        result_df = pd.DataFrame(detailed_data)

        print(f"\n{'='*60}")
        print(f"✅ 成功获取 {len(result_df)} 只基金的完整数据")
        print(f"{'='*60}")

        return result_df

    def save_to_excel(self, data, filename):
        """保存到 Excel"""
        from openpyxl import Workbook
        from openpyxl.utils.dataframe import dataframe_to_rows
        from openpyxl.styles import PatternFill, Font, Alignment

        Path(filename).parent.mkdir(exist_ok=True)

        # 确保基金代码列为字符串格式
        if '基金代码' in data.columns:
            data = data.copy()
            data['基金代码'] = data['基金代码'].astype(str).str.zfill(6)

        wb = Workbook()
        ws = wb.active

        # 写入数据
        for r_idx, row in enumerate(dataframe_to_rows(data, index=False, header=True), 1):
            for c_idx, value in enumerate(row, 1):
                cell = ws.cell(row=r_idx, column=c_idx, value=value)
                # 设置基金代码列为文本格式
                if r_idx == 1 or (c_idx == 1 and '基金代码' in data.columns):
                    cell.number_format = '@'
                # 表头样式
                if r_idx == 1:
                    cell.font = Font(bold=True)
                    cell.fill = PatternFill(start_color="CCE5FF", end_color="CCE5FF", fill_type="solid")
                    cell.alignment = Alignment(horizontal="center")

        wb.save(filename)
        print(f"已保存到: {filename}")

    def calculate_score_multi_period(self, df):
        """
        计算基金综合得分（多维度）
        考虑1年、3年、5年、成立以来的收益、风险、排名等因素
        """
        df = df.copy()

        # 各项指标权重（多维度）
        weights = {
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

        # 标准化函数（0-100分）
        def normalize(series, reverse=False):
            series = pd.to_numeric(series, errors='coerce')
            min_val = series.min()
            max_val = series.max()
            if max_val == min_val or pd.isna(min_val) or pd.isna(max_val):
                return pd.Series([50] * len(series), index=series.index)
            if reverse:
                return 100 * (1 - (series - min_val) / (max_val - min_val))
            return 100 * (series - min_val) / (max_val - min_val)

        scores = pd.DataFrame(index=df.index)

        # === 收益得分 ===
        for period in ['近1年', '近3年', '近5年', '成立来']:
            col = f'{period}收益率'
            if col in df.columns:
                valid_data = pd.to_numeric(df[col], errors='coerce').dropna()
                if len(valid_data) > 0:
                    scores[col] = normalize(df[col])

        # === 夏普比率得分（越高越好）===
        for period in ['近1年', '近3年', '近5年']:
            col = f'{period}夏普比率'
            if col in df.columns:
                valid_data = pd.to_numeric(df[col], errors='coerce').dropna()
                if len(valid_data) > 0:
                    scores[col] = normalize(df[col])

        # === 最大回撤得分（越小越好）===
        for period in ['近1年', '近3年', '近5年']:
            col = f'{period}最大回撤'
            if col in df.columns:
                valid_data = pd.to_numeric(df[col], errors='coerce').dropna()
                if len(valid_data) > 0:
                    scores[f'{period}回撤得分'] = normalize(df[col], reverse=True)

        # === 同类排名得分（越小越好）===
        if '同类排名百分位' in df.columns:
            valid_data = pd.to_numeric(df['同类排名百分位'], errors='coerce').dropna()
            if len(valid_data) > 0:
                scores['同类排名得分'] = normalize(df['同类排名百分位'], reverse=True)

        # === 计算综合得分 ===
        total_score = pd.Series([0.0] * len(df), index=df.index)
        used_weights = 0

        for col, weight in weights.items():
            if col in scores.columns:
                total_score += scores[col] * weight
                used_weights += weight

        # 归一化得分
        if used_weights > 0:
            df['综合得分'] = (total_score / used_weights * 100).round(2)

        return df

    def screen_funds(self, df, conditions):
        """筛选基金"""
        print(f"\n开始筛选基金...")
        print(f"原始数据: {len(df)} 只")

        filtered = df.copy()

        for col, value in conditions.items():
            if col.endswith('_min') and col[:-4] in df.columns:
                col_name = col[:-4]
                # 处理基金规模（格式如 "29.37亿"）
                if col_name == '基金规模':
                    # 提取数字部分
                    filtered[col_name] = filtered[col_name].astype(str).str.extract(r'([\d.]+)')[0]
                    numeric_col = pd.to_numeric(filtered[col_name], errors='coerce')
                    filtered = filtered[numeric_col >= value]
                    print(f"  {col_name} >= {value}亿: 剩余 {len(filtered)} 只")
                else:
                    numeric_col = pd.to_numeric(filtered[col_name], errors='coerce')
                    filtered = filtered[numeric_col >= value]
                    print(f"  {col_name} >= {value}: 剩余 {len(filtered)} 只")
            elif col.endswith('_max') and col[:-4] in df.columns:
                col_name = col[:-4]
                # 处理基金规模（格式如 "29.37亿"）
                if col_name == '基金规模':
                    filtered[col_name] = filtered[col_name].astype(str).str.extract(r'([\d.]+)')[0]
                    numeric_col = pd.to_numeric(filtered[col_name], errors='coerce')
                    filtered = filtered[numeric_col <= value]
                    print(f"  {col_name} <= {value}亿: 剩余 {len(filtered)} 只")
                else:
                    numeric_col = pd.to_numeric(filtered[col_name], errors='coerce')
                    filtered = filtered[numeric_col <= value]
                    print(f"  {col_name} <= {value}: 剩余 {len(filtered)} 只")

        print(f"\n✅ 筛选完成，剩余 {len(filtered)} 只基金")
        return filtered

    def generate_summary(self, df):
        """生成数据摘要"""
        if len(df) == 0:
            return "无数据"

        # 收益指标（只存在的列）
        return_cols = [col for col in ['近1年收益率', '近3年收益率', '近5年收益率', '成立来收益率'] if col in df.columns]
        # 风险指标（只存在的列）
        risk_cols = [col for col in ['近1年最大回撤', '近3年最大回撤', '近5年最大回撤',
                    '近1年夏普比率', '近3年夏普比率', '近5年夏普比率'] if col in df.columns]

        all_cols = return_cols + risk_cols
        if '综合得分' in df.columns:
            all_cols.append('综合得分')

        numeric_df = df[all_cols].select_dtypes(include=['number'])

        summary = f"""
基金数据概览:
- 总数: {len(df)} 只
- 包含维度: {', '.join([c.replace('收益率', '').replace('最大回撤', '回撤') for c in return_cols if '收益率' in c])}

"""
        if return_cols:
            summary += f"收益指标统计:\n{df[return_cols].describe().round(2).to_string()}\n\n"
        if risk_cols:
            summary += f"风险指标统计:\n{df[risk_cols].describe().round(2).to_string()}\n\n"
        if '综合得分' in df.columns:
            summary += f"综合得分统计:\n{df[['综合得分']].describe().round(2).to_string()}"
        return summary
