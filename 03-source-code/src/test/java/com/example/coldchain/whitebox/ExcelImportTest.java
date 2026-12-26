package com.example.coldchain.whitebox;

import com.example.coldchain.pojo.Goods;
import com.example.coldchain.service.ExcelImportService;
import com.example.coldchain.service.ExcelImportService.ImportValidationException;
import com.example.coldchain.service.GoodsService;
import com.example.coldchain.service.DriverService;
import com.example.coldchain.service.VehicleService;
import com.example.coldchain.service.impl.ExcelImportServiceImpl;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.mockito.ArgumentCaptor;
import org.mockito.Mockito;

import java.util.*;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.*;

/**
 * 白盒单测 · F-04 Excel 批量导入
 * 覆盖：全合法入库计数、混合非法行错误行号、ImportValidationException 触发回滚、
 *       人类可读错误文案（不暴露堆栈）、字段转换默认值
 */
@ExtendWith(MockitoExtension.class)
@DisplayName("白盒-F04 Excel导入")
class ExcelImportTest {

    @Mock private GoodsService goodsService;
    @Mock private DriverService driverService;
    @Mock private VehicleService vehicleService;
    @InjectMocks private ExcelImportServiceImpl service;

    private Map<String, Object> goodsRow(String no, String name) {
        Map<String, Object> r = new HashMap<>();
        r.put("goodsNo", no);
        r.put("goodsName", name);
        r.put("goodsCategory", "水果");
        r.put("supplierId", "1");
        r.put("standardTemp", "5");
        r.put("price", "10.5");
        r.put("stock", "100");
        return r;
    }

    @BeforeEach
    void setUp() {
        Mockito.lenient().when(goodsService.add(any())).thenReturn(1);
    }

    @Test
    @DisplayName("全合法行:successCount=总数,不抛异常")
    void allValid_successCount() {
        List<Map<String, Object>> rows = Arrays.asList(
                goodsRow("G001", "榴莲"), goodsRow("G002", "山竹"));
        Map<String, Object> r = service.importRows("goods", rows);
        assertEquals(2, r.get("successCount"));
        assertEquals(2, r.get("total"));
        verify(goodsService, times(2)).add(any());
    }

    @Test
    @DisplayName("混合非法行:抛ImportValidationException含错误行号")
    void mixedRows_throwsWithRowNumbers() {
        when(goodsService.add(any()))
                .thenReturn(1)
                .thenThrow(new RuntimeException("名称已存在"))
                .thenReturn(1);
        List<Map<String, Object>> rows = Arrays.asList(
                goodsRow("G001", "榴莲"), goodsRow("G002", "山竹"), goodsRow("G003", "火龙果"));
        ImportValidationException ex = assertThrows(ImportValidationException.class,
                () -> service.importRows("goods", rows));
        List<Map<String, Object>> errors = ex.getErrors();
        assertEquals(1, errors.size());
        assertEquals(2, errors.get(0).get("row"), "第2行出错");
        assertEquals("名称已存在", errors.get(0).get("reason"));
    }

    @Test
    @DisplayName("错误文案:Duplicate entry转人类可读")
    void duplicateEntry_humanReadable() {
        when(goodsService.add(any())).thenThrow(new RuntimeException("Duplicate entry 'G001' for key 'uk_goods_no'"));
        ImportValidationException ex = assertThrows(ImportValidationException.class,
                () -> service.importRows("goods", Collections.singletonList(goodsRow("G001", "榴莲"))));
        String reason = (String) ex.getErrors().get(0).get("reason");
        assertTrue(reason.contains("数据已存在"));
        assertFalse(reason.contains("Duplicate entry"), "不应暴露数据库原文");
    }

    @Test
    @DisplayName("错误文案:Column cannot be null转中文")
    void columnNotNull_humanReadable() {
        when(goodsService.add(any())).thenThrow(new RuntimeException("Column 'goods_name' cannot be null"));
        ImportValidationException ex = assertThrows(ImportValidationException.class,
                () -> service.importRows("goods", Collections.singletonList(goodsRow("G001", "榴莲"))));
        String reason = (String) ex.getErrors().get(0).get("reason");
        assertTrue(reason.contains("goods_name") && reason.contains("不能为空"));
    }

    @Test
    @DisplayName("未知导入类型拒绝")
    void unknownType_rejected() {
        ImportValidationException ex = assertThrows(ImportValidationException.class,
                () -> service.importRows("unknown", Collections.singletonList(goodsRow("G", "X"))));
        assertTrue(((String) ex.getErrors().get(0).get("reason")).contains("未知导入类型"));
    }

    @Test
    @DisplayName("字段默认值:status=1,空stock=null")
    void fieldDefaults_applied() {
        Map<String, Object> r = goodsRow("G001", "榴莲");
        r.remove("stock"); // 空库存
        service.importRows("goods", Collections.singletonList(r));
        ArgumentCaptor<Goods> cap = ArgumentCaptor.forClass(Goods.class);
        verify(goodsService).add(cap.capture());
        assertEquals(1, cap.getValue().getStatus(), "status 默认 1");
        assertNull(cap.getValue().getStock(), "空 stock 转 null");
    }

    @Test
    @DisplayName("空行列表:successCount=0不抛异常")
    void emptyRows_noError() {
        Map<String, Object> r = service.importRows("goods", Collections.emptyList());
        assertEquals(0, r.get("successCount"));
        assertEquals(0, r.get("total"));
    }
}
